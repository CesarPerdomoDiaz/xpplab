package main

import (
	"context"
	"crypto/sha256"
	"errors"
	"os"
	"path/filepath"
	"syscall"
	"testing"
)

func TestInstallerStagingFailures(t *testing.T) {
	tests := []struct {
		name       string
		data       string
		download   error
		cancel     bool
		wantErr    error
		wantStaged bool
	}{
		{name: "complete", data: "target", wantStaged: true},
		{name: "disk full after a partial write", data: "tar", download: syscall.ENOSPC, wantErr: syscall.ENOSPC},
		{name: "unexpected truncated file", data: "tar"},
		{name: "bytes differ on disk", data: "outage"},
		{name: "canceled before publishing", data: "target", cancel: true, wantErr: context.Canceled},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			cache := t.TempDir()
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			hash := sha256.Sum256([]byte("target"))
			path, err := stageInstaller(ctx, cache, int64(len("target")), hash[:], func(partial string) error {
				if filepath.Ext(partial) != ".part" {
					t.Fatalf("download wrote to an executable path: %s", partial)
				}
				requireOK(t, os.WriteFile(partial, []byte(tc.data), 0600))
				if tc.cancel {
					cancel()
				}
				return tc.download
			})
			if tc.wantStaged {
				requireOK(t, err)
				data, err := os.ReadFile(path)
				requireOK(t, err)
				if filepath.Base(path) != installerName || string(data) != tc.data {
					t.Fatalf("unexpected staged installer %q: %s", path, data)
				}
				contents, err := os.ReadDir(filepath.Dir(path))
				requireOK(t, err)
				if len(contents) != 1 {
					t.Fatalf("unexpected staged contents: %v", contents)
				}
				return
			}
			if path != "" || err == nil || (tc.wantErr != nil && !errors.Is(err, tc.wantErr)) {
				t.Fatalf("unexpected stage result %q, %v", path, err)
			}
			contents, err := os.ReadDir(cache)
			requireOK(t, err)
			if len(contents) != 0 {
				t.Fatalf("incomplete stage left behind: %v", contents)
			}
		})
	}
}
