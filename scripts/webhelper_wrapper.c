/* steamwebhelper.exe stand-in: runs steamwebhelper_real.exe (same folder) with the same
 * command line plus --in-process-gpu, and returns its exit code.
 *
 * On Wine 11 for macOS, Steam's browser must draw with its GPU on (GPU off draws black), and
 * each Wine process has its own Cocoa windows, so Chrome's separate GPU process cannot
 * present into the browser's window. Steam drops -cef-in-process-gpu once GPU web views are
 * on, so the flag is added here. Child processes Chrome starts use the real executable.
 *
 * Steam tracks and ends this process, not the real helper, so the real one runs in a job that
 * closes with this process: when Steam ends a helper it gave up on, nothing is left behind
 * (otherwise each of Steam's restarts orphaned a browser, until macOS ran out of processes).
 *
 * WEBHELPER_EXTRA_ARGS (environment, optional) is appended too, for testing other Chrome flags.
 *
 * Build: x86_64-w64-mingw32-clang -O2 -municode -o steamwebhelper.exe webhelper_wrapper.c */
#define _WIN32_WINNT 0x0a00
#include <windows.h>
#include <wchar.h>
#include "gptk4_display_fix.h"

static const WCHAR extra[] = L" --in-process-gpu";

int wmain(void)
{
    WCHAR path[MAX_PATH], more[1024] = L"", *slash, *cmd, *args = GetCommandLineW();
    STARTUPINFOW si = {.cb = sizeof(si)};
    PROCESS_INFORMATION pi;
    DWORD code = 1;
    BOOL quoted = FALSE;
    size_t len;

    static const WCHAR real_exe[] = L"steamwebhelper_real.exe";
    DWORD exe_len = GetModuleFileNameW(NULL, path, MAX_PATH);
    if (!exe_len || exe_len >= MAX_PATH) return 1;
    if (!(slash = wcsrchr(path, L'\\'))) return 1;
    /* Never run in the real helper's place: that would start itself without end. */
    if (!_wcsicmp(slash + 1, real_exe)) return 1;
    if ((size_t)(slash + 1 - path) + (sizeof(real_exe) / sizeof(real_exe[0])) > MAX_PATH) return 1;
    wcscpy(slash + 1, real_exe);

    /* Skip our own program name (quoted or not) in the command line. */
    for (; *args && (quoted || (*args != L' ' && *args != L'\t')); args++)
        if (*args == L'"') quoted = !quoted;

    if (GetEnvironmentVariableW(L"WEBHELPER_EXTRA_ARGS", more + 1, (DWORD)(sizeof(more) / sizeof(*more)) - 1)) more[0] = L' ';
    len = wcslen(path) + wcslen(args) + wcslen(extra) + wcslen(more) + 3;
    if (!(cmd = HeapAlloc(GetProcessHeap(), 0, len * sizeof(WCHAR)))) return 1;
    swprintf(cmd, len, L"\"%ls\"%ls%ls%ls", path, args, extra, more);

    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit = {0};
    HANDLE job = CreateJobObjectW(NULL, NULL);
    limit.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!job || !SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limit, sizeof(limit))) {
        if (job) CloseHandle(job);
        HeapFree(GetProcessHeap(), 0, cmd);
        return 1;
    }
    WCHAR normal_prio[4] = L"";
    DWORD creation_flags = CREATE_SUSPENDED | BELOW_NORMAL_PRIORITY_CLASS;
    if (GetEnvironmentVariableW(L"WEBHELPER_NORMAL_PRIORITY", normal_prio, (DWORD)(sizeof(normal_prio) / sizeof(*normal_prio))) == 1 &&
        normal_prio[0] == L'1')
        creation_flags = CREATE_SUSPENDED;
    if (!CreateProcessW(path, cmd, NULL, NULL, TRUE, creation_flags, NULL, NULL, &si, &pi)) {
        CloseHandle(job);
        HeapFree(GetProcessHeap(), 0, cmd);
        return 1;
    }
    HeapFree(GetProcessHeap(), 0, cmd);
    if (!AssignProcessToJobObject(job, pi.hProcess)) {
        TerminateProcess(pi.hProcess, 1);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        CloseHandle(job);
        return 1;
    }
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    MVDisplayWatcher watcher=mvStartDisplayWatcher();
    WaitForSingleObject(pi.hProcess, INFINITE);
    mvStopDisplayWatcher(watcher);
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    CloseHandle(job);
    return code;
}
