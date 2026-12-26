#include <windows.h>
#include <tlhelp32.h>
#include <psapi.h>
#include <string>

#pragma comment(lib, "psapi.lib")

// Define undocumented Windows kernel functions for suspending/resuming processes
typedef LONG (NTAPI *NtSuspendProcess)(IN HANDLE ProcessHandle);
typedef LONG (NTAPI *NtResumeProcess)(IN HANDLE ProcessHandle);

extern "C" {

    // 1. Enable debug privileges
    __declspec(dllexport) bool EnableDebugPrivileges() {
        HANDLE hToken;
        TOKEN_PRIVILEGES tp;
        LUID luid;

        if (!OpenProcessToken(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, &hToken)) {
            return false;
        }
        if (!LookupPrivilegeValue(NULL, SE_DEBUG_NAME, &luid)) {
            CloseHandle(hToken);
            return false;
        }

        tp.PrivilegeCount = 1;
        tp.Privileges[0].Luid = luid;
        tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED;

        bool result = AdjustTokenPrivileges(hToken, FALSE, &tp, sizeof(TOKEN_PRIVILEGES), NULL, NULL);
        CloseHandle(hToken);
        return result;
    }

    // 2. Find primary PID by executable name
    __declspec(dllexport) DWORD GetProcessIdByName(const wchar_t* processName) {
        DWORD pid = 0;
        HANDLE hSnapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);

        if (hSnapshot != INVALID_HANDLE_VALUE) {
            PROCESSENTRY32W pe32;
            pe32.dwSize = sizeof(PROCESSENTRY32W);

            if (Process32FirstW(hSnapshot, &pe32)) {
                do {
                    if (_wcsicmp(pe32.szExeFile, processName) == 0) {
                        pid = pe32.th32ProcessID;
                        break;
                    }
                } while (Process32NextW(hSnapshot, &pe32));
            }
            CloseHandle(hSnapshot);
        }
        return pid;
    }

    // 3. Set High Priority
    __declspec(dllexport) bool SetHighPriority(DWORD gamePid) {
        HANDLE hProcess = OpenProcess(PROCESS_SET_INFORMATION, FALSE, gamePid);
        if (hProcess == NULL) return false;

        bool success = SetPriorityClass(hProcess, HIGH_PRIORITY_CLASS);
        CloseHandle(hProcess);
        return success;
    }

    // 4. Free RAM from background processes
    __declspec(dllexport) int FreeBackgroundMemory(DWORD gamePid) {
        DWORD processes[1024], bytesNeeded, processCount;
        int optimizedProcesses = 0;

        if (!EnumProcesses(processes, sizeof(processes), &bytesNeeded)) {
            return 0;
        }

        processCount = bytesNeeded / sizeof(DWORD);

        for (unsigned int i = 0; i < processCount; i++) {
            DWORD currentPid = processes[i];
            if (currentPid == 0 || currentPid == GetCurrentProcessId() || currentPid == gamePid) {
                continue;
            }

            HANDLE hProcess = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, FALSE, currentPid);
            if (hProcess != NULL) {
                if (EmptyWorkingSet(hProcess)) {
                    optimizedProcesses++;
                }
                CloseHandle(hProcess);
            }
        }
        return optimizedProcesses;
    }

    // 5. Combined Boost function
    __declspec(dllexport) int BoostGame(const wchar_t* processName) {
        EnableDebugPrivileges();
        DWORD pid = GetProcessIdByName(processName);
        if (pid == 0) {
            return -1;
        }
        SetHighPriority(pid);
        return FreeBackgroundMemory(pid);
    }

    // 6. Suspend ALL instances of a process (e.g., all chrome.exe tabs)
    __declspec(dllexport) int SuspendProcessByName(const wchar_t* processName) {
        EnableDebugPrivileges();
        HMODULE hNtdll = GetModuleHandleW(L"ntdll.dll");
        if (!hNtdll) return -1;

        NtSuspendProcess pfnNtSuspendProcess = (NtSuspendProcess)GetProcAddress(hNtdll, "NtSuspendProcess");
        if (!pfnNtSuspendProcess) return -1;

        int suspendedCount = 0;
        HANDLE hSnapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);

        if (hSnapshot != INVALID_HANDLE_VALUE) {
            PROCESSENTRY32W pe32;
            pe32.dwSize = sizeof(PROCESSENTRY32W);

            if (Process32FirstW(hSnapshot, &pe32)) {
                do {
                    if (_wcsicmp(pe32.szExeFile, processName) == 0 && pe32.th32ProcessID != GetCurrentProcessId()) {
                        HANDLE hProcess = OpenProcess(PROCESS_SUSPEND_RESUME, FALSE, pe32.th32ProcessID);
                        if (hProcess != NULL) {
                            if (pfnNtSuspendProcess(hProcess) == 0) {
                                suspendedCount++;
                            }
                            CloseHandle(hProcess);
                        }
                    }
                } while (Process32NextW(hSnapshot, &pe32));
            }
            CloseHandle(hSnapshot);
        }
        return suspendedCount;
    }

    // 7. Resume ALL instances of a suspended process
    __declspec(dllexport) int ResumeProcessByName(const wchar_t* processName) {
        EnableDebugPrivileges();
        HMODULE hNtdll = GetModuleHandleW(L"ntdll.dll");
        if (!hNtdll) return -1;

        NtResumeProcess pfnNtResumeProcess = (NtResumeProcess)GetProcAddress(hNtdll, "NtResumeProcess");
        if (!pfnNtResumeProcess) return -1;

        int resumedCount = 0;
        HANDLE hSnapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);

        if (hSnapshot != INVALID_HANDLE_VALUE) {
            PROCESSENTRY32W pe32;
            pe32.dwSize = sizeof(PROCESSENTRY32W);

            if (Process32FirstW(hSnapshot, &pe32)) {
                do {
                    if (_wcsicmp(pe32.szExeFile, processName) == 0 && pe32.th32ProcessID != GetCurrentProcessId()) {
                        HANDLE hProcess = OpenProcess(PROCESS_SUSPEND_RESUME, FALSE, pe32.th32ProcessID);
                        if (hProcess != NULL) {
                            if (pfnNtResumeProcess(hProcess) == 0) {
                                resumedCount++;
                            }
                            CloseHandle(hProcess);
                        }
                    }
                } while (Process32NextW(hSnapshot, &pe32));
            }
            CloseHandle(hSnapshot);
        }
        return resumedCount;
    }
}
