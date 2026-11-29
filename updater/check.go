package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/gofrs/flock"
	"github.com/theupdateframework/go-tuf/v2/metadata"
	"github.com/theupdateframework/go-tuf/v2/metadata/config"
	"github.com/theupdateframework/go-tuf/v2/metadata/fetcher"
	"github.com/theupdateframework/go-tuf/v2/metadata/trustedmetadata"
	"github.com/theupdateframework/go-tuf/v2/metadata/updater"
)

const (
	installerName = "XPPLab-Windows-x64.exe"
	notesName     = "release-notes.md"
	maxInstaller  = 128 << 20
	maxNotes      = 128 << 10
	maxMetadata   = 2 << 20
)

type repository struct {
	base     string
	root     []byte
	cache    string
	http     *http.Client
	progress func(received, total int64)
}

type result struct {
	Status      string `json:"status"`
	Version     string `json:"version,omitempty"`
	Fingerprint string `json:"fingerprint,omitempty"`
	Notes       string `json:"notes,omitempty"`
	Path        string `json:"path,omitempty"`
}

type releaseSelection struct {
	version     string
	fingerprint string
}

func stableVersion(value string) ([3]uint32, error) {
	var parsed [3]uint32
	parts := strings.Split(value, ".")
	if len(parts) != len(parsed) {
		return parsed, fmt.Errorf("expected a stable MAJOR.MINOR.PATCH version, got %q", value)
	}
	for i, part := range parts {
		n, err := strconv.ParseUint(part, 10, 32)
		if err != nil || part != strconv.FormatUint(n, 10) {
			return parsed, fmt.Errorf("invalid stable version %q", value)
		}
		parsed[i] = uint32(n)
	}
	return parsed, nil
}

func newer(available, installed [3]uint32) bool {
	for i := range available {
		if available[i] != installed[i] {
			return available[i] > installed[i]
		}
	}
	return false
}

func (repo repository) check(ctx context.Context, installed string, selection releaseSelection) (result, error) {
	current, err := stableVersion(installed)
	if err != nil {
		return result{}, err
	}
	staging := selection.version != ""
	if staging {
		if _, err := stableVersion(selection.version); err != nil {
			return result{}, err
		}
		if digest, err := hex.DecodeString(selection.fingerprint); err != nil || len(digest) != sha256.Size {
			return result{}, errors.New("staging requires the release fingerprint from discovery")
		}
	} else if selection.fingerprint != "" {
		return result{}, errors.New("a release fingerprint requires a version to stage")
	}
	base, err := url.Parse(repo.base)
	if err != nil || base.Scheme != "https" || base.Host == "" || base.User != nil ||
		base.RawQuery != "" || base.Fragment != "" {
		return result{}, errors.New("update repository requires a fixed HTTPS URL")
	}
	if err := os.MkdirAll(repo.cache, 0700); err != nil {
		return result{}, err
	}
	lock := flock.New(filepath.Join(repo.cache, "metadata.lock"))
	locked, err := lock.TryLock()
	if err != nil {
		return result{}, err
	}
	if !locked {
		return result{}, errors.New("another update check is already running")
	}
	defer lock.Close()

	cfg, err := config.New(repo.base+"/metadata", repo.root)
	if err != nil {
		return result{}, err
	}
	cfg.RemoteTargetsURL = repo.base + "/targets"
	cfg.LocalTargetsDir = filepath.Join(repo.cache, "downloads")
	cfg.MetadataStore = metadataCache{dir: repo.cache, root: repo.root, rootLimit: cfg.MaxRootRotations}
	cfg.MaxDelegations = 1 // The release repository uses only top-level roles.

	client := *repo.http
	client.CheckRedirect = func(*http.Request, []*http.Request) error {
		return errors.New("update repository redirects are disabled")
	}
	if repo.progress != nil {
		transport := client.Transport
		if transport == nil {
			transport = http.DefaultTransport
		}
		client.Transport = progressTransport{transport, repo.progress}
	}
	if err := cfg.SetDefaultFetcherHTTPClient(&client); err != nil {
		return result{}, err
	}
	cfg.Fetcher = boundedFetcher{cfg.Fetcher.(fetcher.ContextFetcher), cfg.RemoteMetadataURL + "/"}
	u, err := updater.NewContext(ctx, cfg)
	if err != nil {
		return result{}, err
	}
	if err := u.RefreshContext(ctx); err != nil {
		return result{}, err
	}
	targets := u.GetTopLevelTargets()
	if targets[installerName] == nil {
		if staging {
			return result{}, errors.New("the selected installer is no longer available")
		}
		return result{Status: "no_update"}, nil
	}
	installer, err := u.GetTargetInfoContext(ctx, installerName)
	if err != nil {
		return result{}, err
	}

	var release struct {
		Version string `json:"version"`
		Channel string `json:"channel"`
	}
	if installer.Custom == nil || json.Unmarshal(*installer.Custom, &release) != nil ||
		release.Channel != "stable" {
		return result{}, errors.New("installer target requires signed stable release information")
	}
	available, err := stableVersion(release.Version)
	if err != nil {
		return result{}, err
	}
	if !newer(available, current) {
		return result{Status: "no_update"}, nil
	}
	if !validTarget(installer, maxInstaller) {
		return result{}, errors.New("installer target has invalid size or SHA-256")
	}
	if staging && selection.version != release.Version {
		return result{}, errors.New("the available release changed; check for updates again")
	}
	if targets[notesName] == nil {
		return result{}, errors.New("the stable release has no authenticated release notes")
	}
	notes, err := u.GetTargetInfoContext(ctx, notesName)
	if err != nil {
		return result{}, err
	}
	if !validTarget(notes, maxNotes) {
		return result{}, errors.New("release notes target has invalid size or SHA-256")
	}
	fingerprint := releaseFingerprint(installer, notes)
	if staging && selection.fingerprint != fingerprint {
		return result{}, errors.New("the installer or release notes changed; check for updates again")
	}
	_, description, err := u.DownloadTargetContext(ctx, notes, "", "")
	if err != nil {
		return result{}, err
	}
	if !utf8.Valid(description) {
		return result{}, errors.New("release notes are not UTF-8")
	}
	if !staging {
		return result{Status: "available", Version: release.Version, Fingerprint: fingerprint, Notes: string(description)}, nil
	}

	path, err := stageInstaller(ctx, cfg.LocalTargetsDir, installer.Length, installer.Hashes["sha256"], func(partial string) error {
		downloadContext := context.WithValue(ctx, observedLength{}, installer.Length)
		_, _, err := u.DownloadTargetContext(downloadContext, installer, partial, "")
		return err
	})
	if err != nil {
		return result{}, err
	}
	return result{Status: "staged", Version: release.Version, Fingerprint: fingerprint, Path: path}, nil
}

func validTarget(target *metadata.TargetFiles, limit int64) bool {
	return target.Length > 0 && target.Length <= limit && len(target.Hashes["sha256"]) == sha256.Size
}

func releaseFingerprint(installer, notes *metadata.TargetFiles) string {
	// Both digests have already been verified as fixed-size signed metadata.
	// The fingerprint identifies the pair the caller saw during discovery.
	var pair [2 * sha256.Size]byte
	copy(pair[:sha256.Size], installer.Hashes["sha256"])
	copy(pair[sha256.Size:], notes.Hashes["sha256"])
	digest := sha256.Sum256(pair[:])
	return hex.EncodeToString(digest[:])
}

type boundedFetcher struct {
	fetcher.ContextFetcher
	metadataPrefix string
}

func (f boundedFetcher) DownloadFile(url string, limit int64, _ time.Duration) ([]byte, error) {
	return f.DownloadFileContext(context.Background(), url, limit)
}

func (f boundedFetcher) DownloadFileContext(ctx context.Context, url string, limit int64) ([]byte, error) {
	if strings.HasPrefix(url, f.metadataPrefix) {
		// A signed reference may supply its own length. Keep an independent
		// resource bound even when that value exceeds the TUF defaults.
		limit = min(limit, maxMetadata)
	}
	return f.ContextFetcher.DownloadFileContext(ctx, url, limit)
}

type metadataCache struct {
	dir       string
	root      []byte
	rootLimit int64
}

func (cache metadataCache) path(role string) (string, error) {
	switch role {
	case metadata.TIMESTAMP, metadata.SNAPSHOT, metadata.TARGETS:
		return filepath.Join(cache.dir, role+".json"), nil
	default:
		return "", fmt.Errorf("unexpected TUF role %q", role)
	}
}

func (cache metadataCache) rootPath(version int64) string {
	return filepath.Join(cache.dir, strconv.FormatInt(version, 10)+".root.json")
}

func readMetadata(path string) ([]byte, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	data, err := io.ReadAll(io.LimitReader(file, maxMetadata+1))
	if err == nil && len(data) > maxMetadata {
		return nil, fmt.Errorf("cached metadata exceeds %d bytes", maxMetadata)
	}
	return data, err
}

func (cache metadataCache) loadRoot(ctx context.Context) ([]byte, error) {
	// go-tuf makes Load(ROOT) its starting trust anchor. Rebuild that anchor
	// from the embedded root and each sequential, signed rotation.
	trusted, err := trustedmetadata.New(cache.root)
	if err != nil {
		return nil, err
	}
	last := cache.root
	for rotations := int64(0); rotations <= cache.rootLimit; rotations++ {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		version := trusted.Root.Signed.Version + 1
		data, err := readMetadata(cache.rootPath(version))
		if errors.Is(err, os.ErrNotExist) {
			return last, nil
		}
		if err != nil {
			return nil, err
		}
		if _, err := trusted.UpdateRoot(data); err != nil {
			return nil, fmt.Errorf("verifying cached TUF root %d: %w", version, err)
		}
		last = data
	}
	return nil, errors.New("too many cached TUF root rotations")
}

func (cache metadataCache) Load(ctx context.Context, role string) ([]byte, error) {
	if role == metadata.ROOT {
		return cache.loadRoot(ctx)
	}
	path, err := cache.path(role)
	if err != nil {
		return nil, err
	}
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	return readMetadata(path)
}

func (cache metadataCache) Persist(ctx context.Context, role string, data []byte) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if len(data) > maxMetadata {
		return fmt.Errorf("metadata exceeds %d bytes", maxMetadata)
	}
	var path string
	if role == metadata.ROOT {
		doc, err := metadata.Root().FromBytes(data)
		if err != nil {
			return err
		}
		path = cache.rootPath(doc.Signed.Version)
	} else {
		var err error
		path, err = cache.path(role)
		if err != nil {
			return err
		}
	}
	file, err := os.CreateTemp(cache.dir, ".metadata-")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	if _, err = file.Write(data); err == nil {
		err = file.Sync()
	}
	closeErr := file.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(file.Name(), path)
}
