package main

import (
	"bufio"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"os/exec"
	"os/user"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"

	"golang.org/x/sys/windows"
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

	ctx, cancel := context.WithTimeout(t.Context(), 150*time.Second)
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
	if handoff := os.Getenv("XPPLAB_UPDATE_TEST_HANDOFF"); handoff != "" {
		checkInterruptedHandoff(t, ctx, update.Path, installed, oldVersion, newVersion)
		runDesktopHandoff(t, ctx, handoff, installed, oldVersion, newVersion, available, update, "locked")
		verifyInstalledVersion(t, installed, oldVersion)
		if fault := os.Getenv("XPPLAB_UPDATE_TEST_ROLLBACK"); fault != "" {
			bytes, err := os.ReadFile(fault)
			requireOK(t, err)
			broken := newFixture(t, bytes)
			broken.publish(t, 1, newVersion, "stable", time.Now().Add(time.Hour))
			testRepo := broken.server(t, nil)
			choice, err := testRepo.check(ctx, oldVersion, releaseSelection{})
			requireOK(t, err)
			staged, err := testRepo.check(ctx, oldVersion, releaseSelection{choice.Version, choice.Fingerprint})
			requireOK(t, err)
			runDesktopHandoff(t, ctx, handoff, installed, oldVersion, newVersion, choice, staged, "replace")
			verifyInstalledVersion(t, installed, oldVersion)
			restored, err := os.ReadFile(userModel)
			requireOK(t, err)
			if string(restored) != model {
				t.Fatal("rolled-back upgrade changed the user's model")
			}
			if _, err := os.Stat(filepath.Join(installed, ".xpplab-install")); !os.IsNotExist(err) {
				t.Fatalf("rolled-back installation retains a transaction: %v", err)
			}
		}
		runDesktopHandoff(t, ctx, handoff, installed, oldVersion, newVersion, available, update, "")
	} else {
		runNSIS(t, ctx, update.Path, "")
	}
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

// Model a desktop that dies after Windows loads setup but before it records
// the update. A waitable event makes the exact instant of its exit testable.
func checkInterruptedHandoff(t *testing.T, ctx context.Context, installer, installed, oldVersion, newVersion string) {
	t.Helper()
	if pendingVersion(t) != "" {
		t.Fatal("expected a fresh installation with no pending update")
	}
	shutdown, err := windows.CreateEvent(nil, 1, 0, nil)
	requireOK(t, err)
	defer windows.CloseHandle(shutdown)
	requireOK(t, windows.SetHandleInformation(shutdown, windows.HANDLE_FLAG_INHERIT, windows.HANDLE_FLAG_INHERIT))
	cmd := exec.CommandContext(ctx, installer, "/S", "/UPDATEVERSION="+newVersion, fmt.Sprintf("/WAITAPP=%d", shutdown))
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, AdditionalInheritedHandles: []syscall.Handle{syscall.Handle(shutdown)}}
	requireOK(t, cmd.Start())
	exited := make(chan error, 1)
	go func() { exited <- cmd.Wait() }()
	select {
	case err := <-exited:
		t.Fatalf("setup exited before the desktop released its shutdown handle: %v", err)
	case <-time.After(3 * time.Second):
	}
	requireOK(t, windows.SetEvent(shutdown))
	err = <-exited
	if err == nil || cmd.ProcessState.ExitCode() != 2 || pendingVersion(t) != "" {
		t.Fatalf("setup failed to reject the interrupted handoff cleanly: %v", err)
	}
	verifyInstalledVersion(t, installed, oldVersion)
}

// Exercise the exact C verification, launch and receipt path used by the
// desktop. Only the test adapter receives the selection from the fixture.
func runDesktopHandoff(t *testing.T, ctx context.Context, launcher, installed, oldVersion, newVersion string, available, update result, failure string) {
	t.Helper()
	work := t.TempDir()
	channel := filepath.Join(work, "restarted.json")
	launch := func(notes string) *exec.Cmd {
		cmd := exec.CommandContext(ctx, launcher, installed, oldVersion, newVersion, update.Path, notes, available.Fingerprint)
		cmd.Dir = work
		cmd.Env = append(os.Environ(), "XPPLAB_CHANNEL="+channel, "XPPLAB_DOCUMENTS="+work)
		if failure == "replace" {
			cmd.Env = append(cmd.Env, "XPPLAB_UPDATE_TEST_FAILREPLACE=4")
		}
		cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
		return cmd
	}
	if err := launch("changed notes").Run(); err == nil {
		t.Fatal("the launcher accepted a different authenticated selection")
	}
	// Flip one byte in a copy to prove the actual launcher checks the
	// installer again. Keep the fixture's original signed installer intact.
	payload, err := os.ReadFile(update.Path)
	requireOK(t, err)
	payload[len(payload)-1] ^= 1
	altered := filepath.Join(work, installerName)
	requireOK(t, os.WriteFile(altered, payload, 0600))
	bad := launch(available.Notes)
	bad.Args[4] = altered
	if err := bad.Run(); err == nil {
		t.Fatal("the launcher accepted a modified installer")
	}
	// A correctly authenticated target can still be an invalid Windows
	// executable. Failure to load it must preserve an earlier retry receipt.
	previous := pendingVersion(t)
	invalid := []byte("not a Windows executable")
	requireOK(t, os.WriteFile(altered, invalid, 0600))
	installerHash, notesHash := sha256.Sum256(invalid), sha256.Sum256([]byte(available.Notes))
	pair := sha256.Sum256(append(installerHash[:], notesHash[:]...))
	bad = launch(available.Notes)
	bad.Args[4], bad.Args[6] = altered, hex.EncodeToString(pair[:])
	if err := bad.Run(); err == nil || pendingVersion(t) != previous {
		t.Fatal("a failed process launch changed the pending update")
	}

	if failure == "locked" {
		path, err := windows.UTF16PtrFromString(filepath.Join(installed, "xpplab.exe"))
		requireOK(t, err)
		file, err := windows.CreateFile(path, windows.GENERIC_READ, windows.FILE_SHARE_READ,
			nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL, 0)
		requireOK(t, err)
		defer windows.CloseHandle(file)
	}
	cmd := launch(available.Notes)
	input, err := cmd.StdinPipe()
	requireOK(t, err)
	output, err := cmd.StdoutPipe()
	requireOK(t, err)
	requireOK(t, cmd.Start())
	defer input.Close()
	line, err := bufio.NewReader(output).ReadString('\n')
	requireOK(t, err)
	if strings.TrimSpace(line) != "waiting for application shutdown" {
		t.Fatalf("unexpected handoff response %q", line)
	}
	verifyInstalledVersion(t, installed, oldVersion)
	if file, err := os.OpenFile(update.Path, os.O_WRONLY, 0); err == nil {
		file.Close()
		t.Fatal("the installer lost its verified-file lock before shutdown")
	}
	_, err = input.Write([]byte("Q\n"))
	requireOK(t, err)
	requireOK(t, cmd.Wait())

	var endpoint struct {
		Port  int
		Token string
		PID   int
	}
	for {
		data, err := os.ReadFile(channel)
		if err == nil && json.Unmarshal(data, &endpoint) == nil && endpoint.Port > 0 && endpoint.PID > 0 {
			break
		}
		if ctx.Err() != nil {
			t.Fatal("installer did not restart the app before the timeout")
		}
		time.Sleep(100 * time.Millisecond)
	}
	app, err := os.FindProcess(endpoint.PID)
	requireOK(t, err)
	defer app.Release()
	t.Cleanup(func() {
		if _, err := os.Stat(channel); err == nil {
			t.Errorf("restarted app did not stop cleanly")
		}
	})
	conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", endpoint.Port), 5*time.Second)
	requireOK(t, err)
	defer conn.Close()
	requireOK(t, conn.SetDeadline(time.Now().Add(10*time.Second)))
	encoder, decoder := json.NewEncoder(conn), json.NewDecoder(conn)
	requireOK(t, encoder.Encode(map[string]string{"token": endpoint.Token, "op": "hello"}))
	var hello struct {
		OK      bool
		Version string
	}
	requireOK(t, decoder.Decode(&hello))
	expected := newVersion
	if failure != "" {
		expected = oldVersion
	}
	if !hello.OK || hello.Version != expected {
		t.Errorf("restarted app reports %+v", hello)
	}
	pending := pendingVersion(t)
	if failure != "" && pending != newVersion {
		t.Errorf("the incomplete upgrade lost its receipt: version %q", pending)
	} else if failure == "" && pending != "" {
		t.Errorf("the installed app did not acknowledge version %q", pending)
	}
	requireOK(t, encoder.Encode(map[string]string{"token": endpoint.Token, "op": "command", "text": "quit"}))
	_, err = app.Wait()
	requireOK(t, err)
}

func pendingVersion(t *testing.T) string {
	t.Helper()
	key, err := registry.OpenKey(registry.CURRENT_USER, `Software\XPPLab`, registry.QUERY_VALUE)
	if err == registry.ErrNotExist {
		return ""
	}
	requireOK(t, err)
	defer key.Close()
	version, _, err := key.GetStringValue("PendingUpdateVersion")
	if err == registry.ErrNotExist {
		return ""
	}
	requireOK(t, err)
	return version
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
