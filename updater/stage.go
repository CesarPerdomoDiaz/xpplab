package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
)

// download must verify the target before returning success. Only expose its
// executable name after the verified file has been flushed and closed.
func stageInstaller(ctx context.Context, cache string, size int64, hash []byte, download func(string) error) (string, error) {
	dir, err := os.MkdirTemp(cache, "verified-")
	if err != nil {
		return "", fmt.Errorf("create update staging directory: %w", err)
	}
	partial := filepath.Join(dir, installerName+".part")
	complete := false
	defer func() {
		if !complete {
			os.Remove(partial)
			os.Remove(dir)
		}
	}()

	if err := download(partial); err != nil {
		return "", fmt.Errorf("stage verified installer: %w", err)
	}
	file, err := os.OpenFile(partial, os.O_RDWR, 0)
	if err != nil {
		return "", fmt.Errorf("open staged installer: %w", err)
	}
	info, err := file.Stat()
	if err == nil && (!info.Mode().IsRegular() || info.Size() != size) {
		err = errors.New("staged installer differs from the signed length")
	}
	if err == nil {
		digest := sha256.New()
		var count int64
		count, err = io.Copy(digest, io.LimitReader(file, size+1))
		if err == nil && (count != size || !bytes.Equal(digest.Sum(nil), hash)) {
			err = errors.New("staged installer differs from the signed SHA-256")
		}
	}
	if err == nil {
		err = file.Sync()
	}
	if err := errors.Join(err, file.Close()); err != nil {
		return "", fmt.Errorf("flush staged installer: %w", err)
	}
	if err := ctx.Err(); err != nil {
		return "", err
	}
	path := filepath.Join(dir, installerName)
	if err := os.Rename(partial, path); err != nil {
		return "", fmt.Errorf("publish staged installer: %w", err)
	}
	complete = true
	return path, nil
}
