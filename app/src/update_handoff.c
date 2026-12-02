/* Windows installer handoff. Only a registered, per-user installation
 * participates. The production helper authenticates the installer/notes
 * pair before it ever offers the button that calls update_install. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>
#include "sha256.h"
#include "update_handoff.h"

static const wchar_t uninstall_key[] =
    L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\XPPLab";
static const wchar_t app_key[] = L"Software\\XPPLab";

static bool wide(const char *value, wchar_t *out, int length) {
  return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value, -1, out, length) > 0;
}

static bool registered(const char *base_dir, const char *version) {
  wchar_t dir[2048], registered_dir[2048], current[40], expected[40];
  DWORD bytes = sizeof registered_dir;
  if (!wide(base_dir, dir, 2048) || !wide(version, expected, 40) ||
      RegGetValueW(HKEY_CURRENT_USER, uninstall_key, L"InstallLocation", RRF_RT_REG_SZ,
                   NULL, registered_dir, &bytes) != ERROR_SUCCESS) return false;
  size_t end = wcslen(dir);
  while (end && (dir[end - 1] == L'\\' || dir[end - 1] == L'/')) dir[--end] = 0;
  for (wchar_t *p = dir; *p; ++p) if (*p == L'/') *p = L'\\';
  bytes = sizeof current;
  return _wcsicmp(dir, registered_dir) == 0 &&
      RegGetValueW(HKEY_CURRENT_USER, uninstall_key, L"DisplayVersion", RRF_RT_REG_SZ,
                   NULL, current, &bytes) == ERROR_SUCCESS && wcscmp(current, expected) == 0;
}

static bool verified(HANDLE file, const char *notes, const char *fingerprint) {
  LARGE_INTEGER length;
  if (!GetFileSizeEx(file, &length) || length.QuadPart <= 0 || length.QuadPart > (128LL << 20))
    return false;
  Sha256 sha;
  unsigned char buffer[32768], pair[64];
  char actual[65];
  DWORD read;
  sha256_init(&sha);
  do {
    if (!ReadFile(file, buffer, sizeof buffer, &read, NULL)) return false;
    sha256_update(&sha, buffer, read);
  } while (read);
  sha256_digest(&sha, pair);
  sha256_init(&sha);
  sha256_update(&sha, notes, strlen(notes));
  sha256_digest(&sha, pair + 32);
  sha256_init(&sha);
  sha256_update(&sha, pair, sizeof pair);
  sha256_hex(&sha, actual);
  return strcmp(fingerprint, actual) == 0;
}

bool update_install(bool editor_dirty, const char *base_dir, const char *installed, const char *selected,
                    const char *path, const char *notes, const char *fingerprint) {
  wchar_t filename[2048], version[40], directory[2048], command[2400];
  if (editor_dirty || !registered(base_dir, installed) || !wide(path, filename, 2048) ||
      !wide(base_dir, directory, 2048) ||
      !*selected || strspn(selected, "0123456789.") != strlen(selected) ||
      !wide(selected, version, 40)) return false;
  SECURITY_ATTRIBUTES inherit = {sizeof inherit, NULL, TRUE};
  HANDLE file = CreateFileW(filename, GENERIC_READ, FILE_SHARE_READ, &inherit,
                            OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, NULL);
  if (file == INVALID_HANDLE_VALUE) return false;
  bool launched = false;
  HANDLE parent = NULL;
  STARTUPINFOEXW startup = {0};
  PROCESS_INFORMATION process = {0};
  SIZE_T size = 0;
  HKEY receipt = NULL;
  if (!verified(file, notes, fingerprint)) goto done;
  /* Launch the final path of the locked file, including when a component
   * of the user cache path is a junction. Use the installed package as the
   * working directory; the desktop normally works in the model's folder. */
  DWORD length = GetFinalPathNameByHandleW(file, filename, 2048, FILE_NAME_NORMALIZED);
  if (!length || length >= 2048) goto done;
  /* The installer waits on this exact process, even if its PID gets reused.
   * Keep the verified bytes locked against replacement through setup. */
  if (!DuplicateHandle(GetCurrentProcess(), GetCurrentProcess(), GetCurrentProcess(),
                       &parent, SYNCHRONIZE, TRUE, 0)) goto done;
  InitializeProcThreadAttributeList(NULL, 1, 0, &size);
  LPPROC_THREAD_ATTRIBUTE_LIST attrs = HeapAlloc(GetProcessHeap(), 0, size);
  if (!attrs) goto done;
  if (InitializeProcThreadAttributeList(attrs, 1, 0, &size)) {
    startup.StartupInfo.cb = sizeof startup;
    startup.lpAttributeList = attrs;
    HANDLE handles[] = {parent, file};
    int n = swprintf(command, sizeof command / sizeof *command,
                     L"\"%ls\" /S /UPDATEVERSION=%ls /WAITAPP=%lu",
                     filename, version, HandleToULong(parent));
    if (n > 0 && UpdateProcThreadAttribute(attrs, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                           handles, sizeof handles, NULL, NULL) &&
        RegCreateKeyExW(HKEY_CURRENT_USER, app_key, 0, NULL, 0, KEY_SET_VALUE, NULL,
                        &receipt, NULL) == ERROR_SUCCESS &&
        CreateProcessW(filename, command, NULL, NULL, TRUE,
                       EXTENDED_STARTUPINFO_PRESENT | CREATE_SUSPENDED,
                       NULL, directory, &startup.StartupInfo, &process)) {
      /* Preserve an earlier interrupted-update receipt if Windows cannot
       * load the new installer. Publish the retry only after it loads,
       * before letting it read the receipt in its first thread. */
      launched = RegSetValueExW(receipt, L"PendingUpdateVersion", 0, REG_SZ,
                                (const BYTE *)version, (DWORD)((wcslen(version) + 1) *
                                sizeof *version)) == ERROR_SUCCESS &&
                 ResumeThread(process.hThread) != (DWORD)-1;
      if (!launched) TerminateProcess(process.hProcess, 2);
      CloseHandle(process.hThread);
      CloseHandle(process.hProcess);
    }
    DeleteProcThreadAttributeList(attrs);
  }
  HeapFree(GetProcessHeap(), 0, attrs);
done:
  if (receipt) RegCloseKey(receipt);
  if (parent) CloseHandle(parent);
  CloseHandle(file);
  return launched;
}

bool update_receipt(const char *base_dir, const char *running, char *expected, size_t capacity) {
  wchar_t value[40];
  DWORD bytes = sizeof value;
  if (!registered(base_dir, running) ||
      RegGetValueW(HKEY_CURRENT_USER, app_key, L"PendingUpdateVersion", RRF_RT_REG_SZ,
                   NULL, value, &bytes) != ERROR_SUCCESS ||
      !WideCharToMultiByte(CP_UTF8, 0, value, -1, expected, (int)capacity, NULL, NULL) ||
      !expected[0] || strspn(expected, "0123456789.") != strlen(expected)) return false;
  if (!strcmp(expected, running)) {
    /* A successful launch of the actual installed version confirms the update. */
    RegDeleteKeyValueW(HKEY_CURRENT_USER, app_key, L"PendingUpdateVersion");
  }
  return true;
}
