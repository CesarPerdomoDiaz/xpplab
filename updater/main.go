// xpplab-update checks and stages updates for the Windows installer edition.
package main

import (
	"bytes"
	"context"
	_ "embed"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"time"
)

const stableRepository = "https://cesarperdomodiaz.github.io/xpplab/updates/stable"

// The production root is replaced through a reviewed source change after
// key custody is established. There is no environment or command-line override.
//
//go:embed trust/production-root.json
var productionRoot []byte

func writeDesktopCheck(w io.Writer, outcome result) error {
	switch outcome.Status {
	case "unconfigured", "no_update", "available":
		_, err := fmt.Fprintf(w, "XPPLAB-UPDATE-1\n%s\n%s\n%s", outcome.Status, outcome.Version, outcome.Notes)
		return err
	default:
		return fmt.Errorf("unexpected desktop discovery status %q", outcome.Status)
	}
}

func main() {
	stage := flag.String("stage", "", "stage this exact version after verification")
	fingerprint := flag.String("fingerprint", "", "installer and notes fingerprint returned by discovery")
	installed := flag.String("installed", "", "installed XPP Lab version")
	desktop := flag.Bool("desktop-check", false, "write the desktop discovery response")
	flag.Parse()
	if flag.NArg() != 0 || *installed == "" || (*desktop && (*stage != "" || *fingerprint != "")) {
		flag.Usage()
		os.Exit(2)
	}

	var outcome result
	var err error
	if runtime.GOOS != "windows" || runtime.GOARCH != "amd64" ||
		bytes.Equal(bytes.TrimSpace(productionRoot), []byte("null")) {
		outcome = result{Status: "unconfigured"}
	} else {
		ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
		defer cancel()
		var cache string
		cache, err = os.UserCacheDir()
		if err == nil {
			client := &http.Client{Timeout: 20 * time.Second}
			outcome, err = (repository{
				base: stableRepository, root: productionRoot,
				cache: filepath.Join(cache, "XPP Lab", "updates", "stable"),
				http:  client,
			}).check(ctx, *installed, releaseSelection{version: *stage, fingerprint: *fingerprint})
		}
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if *desktop {
		err = writeDesktopCheck(os.Stdout, outcome)
	} else {
		err = json.NewEncoder(os.Stdout).Encode(outcome)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
