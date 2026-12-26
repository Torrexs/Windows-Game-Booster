#include <windows.h>
#include <tlhelp32.h>
#include <psapi.h>
#include <iostream>
#include <string>

#pragma comment(lib, "psapi.lib")

// 1. Enable debug privileges (required to access system processes)
bool EnableDebugPrivileges() {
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

// 2. Find Process ID (PID) by executable name
DWORD GetProcessIdByName(const std::wstring& processName) {
    DWORD pid = 0;
    HANDLE hSnapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);

    if (hSnapshot != INVALID_HANDLE_VALUE) {
        PROCESSENTRY32W pe32;
        pe32.dwSize = sizeof(PROCESSENTRY32W);

        if (Process32FirstW(hSnapshot, &pe32)) {
            do {
                if (_wcsicmp(pe32.szExeFile, processName.c_str()) == 0) {
                    pid = pe32.th32ProcessID;
                    break;
                }
            } while (Process32NextW(hSnapshot, &pe32));
        }
        CloseHandle(hSnapshot);
    }
    return pid;
}

// 3. Set high CPU priority for the target game
bool SetHighPriority(DWORD gamePid) {
    HANDLE hProcess = OpenProcess(PROCESS_SET_INFORMATION, FALSE, gamePid);
    if (hProcess == NULL) {
        return false;
    }

    // HIGH_PRIORITY_CLASS is safe and effective. Avoid REALTIME_PRIORITY_CLASS.
    bool success = SetPriorityClass(hProcess, HIGH_PRIORITY_CLASS);
    CloseHandle(hProcess);
    return success;
}

// 4. Free RAM (Working Set) from background processes
int FreeBackgroundMemory(DWORD gamePid) {
    DWORD processes[1024], bytesNeeded, processCount;
    int optimizedProcesses = 0;

    if (!EnumProcesses(processes, sizeof(processes), &bytesNeeded)) {
        return 0;
    }

    processCount = bytesNeeded / sizeof(DWORD);

    for (unsigned int i = 0; i < processCount; i++) {
        DWORD currentPid = processes[i];

        // Ignore System Idle Process (0), this booster app, and the target game
        if (currentPid == 0 || currentPid == GetCurrentProcessId() || currentPid == gamePid) {
            continue;
        }

        HANDLE hProcess = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, FALSE, currentPid);
        if (hProcess != NULL) {
            // Empty working set (moves inactive RAM to the page file)
            if (EmptyWorkingSet(hProcess)) {
                optimizedProcesses++;
            }
            CloseHandle(hProcess);
        }
    }
    return optimizedProcesses;
}

int main() {
    std::cout << "=== Game Booster Base (C++) ===\n\n";

    if (EnableDebugPrivileges()) {
        std::cout << "[OK] Admin/Debug privileges enabled.\n";
    } else {
        std::cout << "[WARNING] Run as Administrator for best results.\n";
    }

    std::wstring gameName;
    std::wcout << L"\nEnter the game executable name (e.g., notepad.exe): ";
    std::wcin >> gameName;

    DWORD gamePid = GetProcessIdByName(gameName);

    if (gamePid == 0) {
        std::cout << "[ERROR] Running process not found.\n";
        return 1;
    }

    std::cout << "[INFO] Process found (PID: " << gamePid << "). Optimizing...\n";

    // Apply high priority
    if (SetHighPriority(gamePid)) {
        std::cout << "[OK] CPU priority set to HIGH.\n";
    } else {
        std::cout << "[ERROR] Could not change process priority.\n";
    }

    // Free RAM
    int cleanedCount = FreeBackgroundMemory(gamePid);
    std::cout << "[OK] RAM freed across " << cleanedCount << " background processes.\n";

    std::cout << "\nOptimization complete. Press Enter to exit...";
    std::cin.ignore();
    std::cin.get();

    return 0;
}
