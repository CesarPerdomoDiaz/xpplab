package main

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"os/user"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"

	"golang.org/x/sys/windows/registry"
)

const uninstallKey = `Software\Microsoft\Windows\CurrentVersion\Uninstall\XPPLab`

// This opt-in development test exercises two real NSIS installers. It must
// run in a test account with no pre-existing XPP Lab installation.
func TestPackagedUpgrade(t *testing.T) {
	if expect := os.Getenv("XPPLAB_UPDATE_TEST_USER"); expect != "" {
		current, err := user.Current()
		requireOK(t, err)
		parts := strings.Split(current.Username, "\\")
		if !strings.EqualFold(parts[len(parts)-1], expect) {
			t.Fatalf("expected Windows test user %q, got %q", expect, current.Username)
		}
	}
	oldPath := os.Getenv("XPPLAB_UPDATE_TEST_OLD")
	newPath := os.Getenv("XPPLAB_UPDATE_TEST_NEW")
	if oldPath == "" && newPath == "" {
		t.Skip("set XPPLAB_UPDATE_TEST_OLD and XPPLAB_UPDATE_TEST_NEW to two packaged Windows builds")
	}
	if oldPath == "" || newPath == "" {
		t.Fatal("the packaged upgrade test requires both installer paths")
	}
	oldVersion, newVersion := "0.1.3", "0.1.4"
	if versions := os.Getenv("XPPLAB_UPDATE_TEST_VERSIONS"); versions != "" {
		var ok bool
		oldVersion, newVersion, ok = strings.Cut(versions, ",")
		if !ok {
			t.Fatal("XPPLAB_UPDATE_TEST_VERSIONS must be OLD,NEW")
		}
	}
	from, err := stableVersion(oldVersion)
	requireOK(t, err)
	to, err := stableVersion(newVersion)
	requireOK(t, err)
	if !newer(to, from) {
		t.Fatal("the new test version must be newer than the old version")
	}
	oldPath, err = filepath.Abs(oldPath)
	requireOK(t, err)
	if existing, err := registry.OpenKey(registry.CURRENT_USER, uninstallKey, registry.QUERY_VALUE); err == nil {
		existing.Close()
		t.Fatal("a Windows XPP Lab installation is already present")
	} else if err != registry.ErrNotExist {
		t.Fatal(err)
	}

	info, err := os.Stat(newPath)
	requireOK(t, err)
	if info.Size() > maxInstaller {
		t.Fatal("test package exceeds the installer target limit")
	}
	payload, err := os.ReadFile(newPath)
	requireOK(t, err)
	fixture := newFixture(t, payload)
	fixture.publish(t, 1, newVersion, "stable", time.Now().Add(time.Hour))
	repo := fixture.server(t, nil)

	work := t.TempDir()
	installed := filepath.Join(work, "XPP Lab instalación")
	uninstall := filepath.Join(installed, "Uninstall.exe")
	t.Cleanup(func() {
		if _, err := os.Stat(uninstall); err != nil {
			return
		}
		ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
		defer cancel()
		cmd := exec.CommandContext(ctx, uninstall, "/S")
		cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
		if err := cmd.Run(); err != nil {
			t.Error(err)
			return
		}
		for ctx.Err() == nil {
			if _, err := os.Stat(uninstall); os.IsNotExist(err) {
				return
			}
			time.Sleep(50 * time.Millisecond)
		}
		t.Error("the fixture uninstaller did not finish")
	})

	ctx, cancel := context.WithTimeout(t.Context(), 60*time.Second)
	defer cancel()
	runNSIS(t, ctx, oldPath, "/D="+installed)
	verifyInstalledVersion(t, installed, oldVersion)
	userModel := filepath.Join(installed, "my-model.ode")
	const model = "x'= -x\nx(0)=1\n@ total=2\ndone\n"
	requireOK(t, os.WriteFile(userModel, []byte(model), 0600))

	available, err := repo.check(ctx, oldVersion, releaseSelection{})
	requireOK(t, err)
	if available.Status != "available" || available.Version != newVersion || available.Notes == "" {
		t.Fatalf("discovery returned %+v", available)
	}
	update, err := repo.check(ctx, oldVersion, releaseSelection{available.Version, available.Fingerprint})
	requireOK(t, err)
	if update.Status != "staged" || update.Version != newVersion {
		t.Fatalf("stage returned %+v", update)
	}
	runNSIS(t, ctx, update.Path, "")
	verifyInstalledVersion(t, installed, newVersion)
	if os.Getenv("XPPLAB_UPDATE_TEST_REQUIRE_HELPER") == "1" {
		helper := exec.CommandContext(ctx, filepath.Join(installed, "xpplab-update.exe"),
			"-desktop", "-installed", newVersion)
		helper.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
		output, err := helper.CombinedOutput()
		requireOK(t, err)
		if strings.TrimSpace(string(output)) != "XPPLAB-UPDATE-2\nunconfigured" {
			t.Fatalf("packaged helper with disabled trust returned %q", output)
		}
	}
	current, err := repo.check(ctx, newVersion, releaseSelection{})
	requireOK(t, err)
	if current.Status != "no_update" {
		t.Fatalf("discovery after the upgrade returned %+v", current)
	}
	content, err := os.ReadFile(userModel)
	requireOK(t, err)
	if string(content) != model {
		t.Fatal("upgrade changed the user's model")
	}
	shot, log := filepath.Join(work, "updated.png"), filepath.Join(work, "updated.log")
	app := exec.CommandContext(ctx, filepath.Join(installed, "xpplab.exe"), userModel,
		"--screenshot", shot, "--log", log, "--frames", "8")
	app.Dir = work
	system := os.Getenv("SystemRoot")
	app.Env = append(os.Environ(), "PATH="+filepath.Join(system, "System32")+";"+system, "XPPLAB_DOCUMENTS="+work)
	if out, err := app.CombinedOutput(); err != nil {
		t.Fatalf("start updated application: %v\n%s", err, out)
	}
	out, err := os.ReadFile(log)
	requireOK(t, err)
	if !strings.Contains(string(out), "XPP Lab "+newVersion) ||
		!strings.Contains(string(out), "Loaded my-model.ode:") {
		t.Fatalf("updated application or preserved model did not load:\n%s", out)
	}
}

func runNSIS(t *testing.T, ctx context.Context, path, extra string) {
	t.Helper()
	cmd := exec.CommandContext(ctx, path)
	// NSIS expects /D= last and the destination unquoted.
	cmd.SysProcAttr = &syscall.SysProcAttr{
		CmdLine: fmt.Sprintf(`"%s" /S %s`, path, extra), HideWindow: true,
	}
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("installer %s: %v\n%s", path, err, out)
	}
}

func verifyInstalledVersion(t *testing.T, location, version string) {
	t.Helper()
	key, err := registry.OpenKey(registry.CURRENT_USER, uninstallKey, registry.QUERY_VALUE)
	requireOK(t, err)
	defer key.Close()
	gotLocation, _, err := key.GetStringValue("InstallLocation")
	requireOK(t, err)
	gotVersion, _, err := key.GetStringValue("DisplayVersion")
	requireOK(t, err)
	if gotLocation != location || gotVersion != version {
		t.Fatalf("expected %s in %s, got %s in %s", version, location, gotVersion, gotLocation)
	}
}
