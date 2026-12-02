package main

import (
	"bytes"
	"context"
	"crypto"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/sigstore/sigstore/pkg/signature"
	"github.com/theupdateframework/go-tuf/v2/metadata"
)

type signedFixture struct {
	root        []byte
	keys        map[string]signature.SignerVerifier
	files       map[string][]byte
	payload     []byte
	notes       string
	fingerprint string
}

func newFixture(t *testing.T, payload []byte) *signedFixture {
	t.Helper()
	f := &signedFixture{
		keys: make(map[string]signature.SignerVerifier), files: make(map[string][]byte),
		payload: payload,
		notes:   "# Release notes\n\nMorris–Lecar example is included.\n",
	}
	root := metadata.Root(time.Now().Add(time.Hour))
	root.Signed.ConsistentSnapshot = true
	for _, role := range []string{metadata.ROOT, metadata.TARGETS, metadata.SNAPSHOT, metadata.TIMESTAMP} {
		public, private, err := ed25519.GenerateKey(rand.Reader)
		requireOK(t, err)
		key, err := metadata.KeyFromPublicKey(public)
		requireOK(t, err)
		requireOK(t, root.Signed.AddKey(key, role))
		f.keys[role], err = signature.LoadSignerVerifier(private, crypto.Hash(0))
		requireOK(t, err)
	}
	f.root = signedBytes(t, root, f.keys[metadata.ROOT])
	return f
}

func requireOK(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func signedBytes[T metadata.Roles](t *testing.T, doc *metadata.Metadata[T], signer signature.Signer) []byte {
	t.Helper()
	_, err := doc.Sign(signer)
	requireOK(t, err)
	data, err := doc.ToBytes(false)
	requireOK(t, err)
	return data
}

func metaFile(version int64, data []byte) *metadata.MetaFiles {
	sum := sha256.Sum256(data)
	m := metadata.MetaFile(version)
	m.Length = int64(len(data))
	m.Hashes = metadata.Hashes{"sha256": sum[:]}
	return m
}

func targetURL(target *metadata.TargetFiles) string {
	return "/targets/" + hex.EncodeToString(target.Hashes["sha256"]) + "." + target.Path
}

func (f *signedFixture) publish(t *testing.T, n int64, version, channel string, expires time.Time) string {
	t.Helper()
	description, err := metadata.TargetFile().FromBytes(notesName, []byte(f.notes), "sha256")
	requireOK(t, err)
	installer, err := metadata.TargetFile().FromBytes(installerName, f.payload, "sha256")
	requireOK(t, err)
	custom, err := json.Marshal(map[string]string{"version": version, "channel": channel})
	requireOK(t, err)
	raw := json.RawMessage(custom)
	installer.Custom = &raw
	f.fingerprint = releaseFingerprint(installer, description)

	targets := metadata.Targets(expires)
	targets.Signed.Version = n
	targets.Signed.Targets[notesName] = description
	if version != "" {
		targets.Signed.Targets[installerName] = installer
	}
	tg := signedBytes(t, targets, f.keys[metadata.TARGETS])
	snapshot := metadata.Snapshot(expires)
	snapshot.Signed.Version = n
	snapshot.Signed.Meta["targets.json"] = metaFile(n, tg)
	sn := signedBytes(t, snapshot, f.keys[metadata.SNAPSHOT])
	timestamp := metadata.Timestamp(expires)
	timestamp.Signed.Version = n
	timestamp.Signed.Meta["snapshot.json"] = metaFile(n, sn)
	ts := signedBytes(t, timestamp, f.keys[metadata.TIMESTAMP])

	nstr := strconv.FormatInt(n, 10)
	f.files["/metadata/"+nstr+".targets.json"] = tg
	f.files["/metadata/"+nstr+".snapshot.json"] = sn
	f.files["/metadata/timestamp.json"] = ts
	f.files[targetURL(description)] = []byte(f.notes)
	f.files[targetURL(installer)] = f.payload
	return targetURL(installer)
}

func (f *signedFixture) server(t *testing.T, hook func(http.ResponseWriter, *http.Request) bool) repository {
	t.Helper()
	s := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if hook != nil && hook(w, r) {
			return
		}
		if data, found := f.files[r.URL.Path]; found {
			_, _ = w.Write(data)
			return
		}
		http.NotFound(w, r)
	}))
	t.Cleanup(s.Close)
	return repository{base: s.URL, root: f.root, cache: t.TempDir(), http: s.Client()}
}

func TestCheckAndStage(t *testing.T) {
	f := newFixture(t, []byte("signed installer bytes"))
	f.publish(t, 1, "0.1.10", "stable", time.Now().Add(time.Hour))
	repo := f.server(t, nil)
	var events [][2]int64
	repo.progress = func(received, total int64) { events = append(events, [2]int64{received, total}) }
	got, err := repo.check(t.Context(), "0.1.9", releaseSelection{})
	requireOK(t, err)
	if got.Status != "available" || got.Version != "0.1.10" ||
		!strings.Contains(got.Notes, "Morris–Lecar") || got.Path != "" {
		t.Fatalf("check returned %+v", got)
	}
	if len(events) != 0 {
		t.Fatalf("discovery reported installer progress: %v", events)
	}
	got, err = repo.check(t.Context(), "0.1.9", releaseSelection{got.Version, got.Fingerprint})
	requireOK(t, err)
	if got.Status != "staged" || got.Version != "0.1.10" {
		t.Fatalf("stage returned %+v", got)
	}
	actual, err := os.ReadFile(got.Path)
	requireOK(t, err)
	if !bytes.Equal(actual, f.payload) {
		t.Fatal("staged installer differs from the signed target")
	}
	size := int64(len(f.payload))
	if len(events) != 2 || events[0] != [2]int64{0, size} || events[1] != [2]int64{size, size} {
		t.Fatalf("unexpected installer progress %v", events)
	}
	var wire bytes.Buffer
	requireOK(t, writeDesktopResult(&wire, got))
	if !strings.HasPrefix(wire.String(), "XPPLAB-UPDATE-2\nstaged\n0.1.10\n"+got.Fingerprint+"\n") ||
		!strings.HasSuffix(wire.String(), got.Path) {
		t.Fatalf("unexpected terminal staging frame %q", wire.String())
	}
}

func TestDesktopCancelDuringDownload(t *testing.T) {
	f := newFixture(t, bytes.Repeat([]byte{'X'}, 2<<20))
	f.publish(t, 1, "0.1.10", "stable", time.Now().Add(time.Hour))
	repo := f.server(t, nil)
	selected, err := repo.check(t.Context(), "0.1.9", releaseSelection{})
	requireOK(t, err)
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	repo.progress = func(received, _ int64) {
		if received >= 512<<10 {
			desktopCancellation(strings.NewReader("C"), cancel)
		}
	}
	got, err := repo.check(ctx, "0.1.9", releaseSelection{selected.Version, selected.Fingerprint})
	if !errors.Is(err, context.Canceled) || got.Path != "" {
		t.Fatalf("expected a cancelled download without a staged installer, got %+v, %v", got, err)
	}
	entries, err := os.ReadDir(filepath.Join(repo.cache, "downloads"))
	requireOK(t, err)
	for _, entry := range entries {
		if strings.HasPrefix(entry.Name(), "verified-") {
			t.Fatalf("cancellation left a staging directory: %s", entry.Name())
		}
	}
}

func TestNoUpdate(t *testing.T) {
	for _, version := range []string{"", "0.1.3", "0.1.2"} {
		t.Run("release="+version, func(t *testing.T) {
			f := newFixture(t, []byte("payload"))
			f.publish(t, 1, version, "stable", time.Now().Add(time.Hour))
			got, err := f.server(t, nil).check(t.Context(), "0.1.3", releaseSelection{})
			requireOK(t, err)
			if got.Status != "no_update" {
				t.Fatalf("returned %+v", got)
			}
		})
	}
}

func TestCachedRootsStayAnchored(t *testing.T) {
	bootstrap := newFixture(t, nil)
	rotated := newFixture(t, []byte("signed installer bytes"))
	doc, err := metadata.Root().FromBytes(rotated.root)
	requireOK(t, err)
	doc.Signed.Version = 2
	doc.Signatures = nil
	_, err = doc.Sign(bootstrap.keys[metadata.ROOT])
	requireOK(t, err)
	rotated.files["/metadata/2.root.json"] = signedBytes(t, doc, rotated.keys[metadata.ROOT])
	rotated.publish(t, 1, "0.1.4", "stable", time.Now().Add(time.Hour))
	repo := rotated.server(t, nil)
	repo.root = bootstrap.root

	// An arbitrary root stored under the old unversioned name is ignored.
	legacy := filepath.Join(repo.cache, "root.json")
	requireOK(t, os.WriteFile(legacy, newFixture(t, nil).root, 0600))
	for attempt := 0; attempt < 2; attempt++ {
		got, err := repo.check(t.Context(), "0.1.3", releaseSelection{})
		requireOK(t, err)
		if got.Status != "available" || got.Version != "0.1.4" {
			t.Fatalf("check after rotation returned %+v", got)
		}
		delete(rotated.files, "/metadata/2.root.json")
	}

	// Even a self-signed root at the right version needs the bootstrap signature.
	doc.Signatures = nil
	foreign := signedBytes(t, doc, rotated.keys[metadata.ROOT])
	requireOK(t, os.WriteFile(filepath.Join(repo.cache, "2.root.json"), foreign, 0600))
	if _, err := repo.check(t.Context(), "0.1.3", releaseSelection{}); err == nil ||
		!strings.Contains(err.Error(), "verifying cached TUF root 2") {
		t.Fatalf("cache root without bootstrap authorization: %v", err)
	}
}

func TestMetadataLengthBound(t *testing.T) {
	f := newFixture(t, []byte("installer"))
	expires := time.Now().Add(time.Hour)
	f.publish(t, 1, "0.1.4", "stable", expires)
	oversize := bytes.Repeat([]byte{' '}, maxMetadata+1)
	timestamp := metadata.Timestamp(expires)
	timestamp.Signed.Meta["snapshot.json"] = metaFile(1, oversize)
	f.files["/metadata/timestamp.json"] = signedBytes(t, timestamp, f.keys[metadata.TIMESTAMP])
	f.files["/metadata/1.snapshot.json"] = oversize
	repo := f.server(t, nil)
	_, err := repo.check(t.Context(), "0.1.3", releaseSelection{})
	var tooLong *metadata.ErrDownloadLengthMismatch
	if !errors.As(err, &tooLong) {
		t.Fatalf("signed oversized metadata was not stopped at the byte limit: %v", err)
	}

	cache := metadataCache{dir: repo.cache}
	requireOK(t, os.WriteFile(filepath.Join(repo.cache, "snapshot.json"), oversize, 0600))
	if _, err := cache.Load(t.Context(), metadata.SNAPSHOT); err == nil ||
		!strings.Contains(err.Error(), "cached metadata exceeds") {
		t.Fatalf("oversized cache entry was not rejected: %v", err)
	}
}

func TestRefusedUpdates(t *testing.T) {
	for _, problem := range []string{
		"wrong signer", "expired timestamp", "malformed timestamp", "metadata rollback",
		"preview channel", "prerelease version", "changed release", "corrupt installer",
		"same version with changed installer", "same version with changed notes",
		"partial download", "redirect", "untrusted TLS", "cancelled download",
		"unwritable staging directory",
	} {
		t.Run(problem, func(t *testing.T) {
			f := newFixture(t, []byte("signed installer bytes"))
			expires := time.Now().Add(time.Hour)
			channel, version, selected := "stable", "0.1.4", "0.1.4"
			if problem == "expired timestamp" {
				expires = time.Now().Add(-time.Hour)
			}
			if problem == "preview channel" {
				channel = "preview"
			}
			if problem == "prerelease version" {
				version = "0.1.4-rc.1"
			}
			if problem == "changed release" {
				selected = "0.1.5"
			}
			installer := f.publish(t, 1, version, channel, expires)
			requested := releaseSelection{selected, f.fingerprint}
			if problem == "corrupt installer" {
				f.files[installer] = bytes.Repeat([]byte{'X'}, len(f.payload))
			}
			if problem == "malformed timestamp" {
				f.files["/metadata/timestamp.json"] = []byte("{")
			}
			repo := f.server(t, func(w http.ResponseWriter, r *http.Request) bool {
				if r.URL.Path != installer {
					return false
				}
				switch problem {
				case "redirect":
					http.Redirect(w, r, "/wrong-origin-or-file", http.StatusFound)
					return true
				case "partial download":
					w.Header().Set("Content-Length", strconv.Itoa(len(f.payload)))
					_, _ = w.Write(f.payload[:len(f.payload)/2])
					return true
				}
				return false
			})
			ctx := t.Context()
			switch problem {
			case "wrong signer":
				repo.root = newFixture(t, nil).root
			case "metadata rollback":
				f.publish(t, 2, version, channel, expires)
				_, err := repo.check(ctx, "0.1.3", releaseSelection{})
				requireOK(t, err)
				f.publish(t, 1, version, channel, expires)
			case "same version with changed installer":
				f.payload = []byte("a different installer for the same version")
				f.publish(t, 2, version, channel, expires)
			case "same version with changed notes":
				f.notes = "# Changed notes for the same version\n"
				f.publish(t, 2, version, channel, expires)
			case "untrusted TLS":
				repo.http = &http.Client{}
			case "cancelled download":
				cancelled, stop := context.WithCancel(ctx)
				stop()
				ctx = cancelled
			case "unwritable staging directory":
				requireOK(t, os.WriteFile(filepath.Join(repo.cache, "downloads"), nil, 0600))
			}
			got, err := repo.check(ctx, "0.1.3", requested)
			if err == nil || got.Path != "" {
				t.Fatalf("expected rejection without a staged path, got %+v (%v)", got, err)
			}
			if strings.HasPrefix(problem, "same version") &&
				!strings.Contains(err.Error(), "installer or release notes changed") {
				t.Fatalf("the release fingerprint should reject the new contents: %v", err)
			}
			files, err := filepath.Glob(filepath.Join(repo.cache, "downloads", "verified-*", installerName))
			requireOK(t, err)
			if len(files) != 0 {
				t.Fatalf("rejected update left an installer: %v", files)
			}
		})
	}
}
