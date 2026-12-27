# System Performance & Game Booster (C++ / Python)

A lightweight Windows performance optimization utility built with a hybrid architecture: a low-level **C++ Win32 API engine** compiled as a `.dll` and a modern **Python (CustomTkinter)** graphical interface.

## Overview
Designed to help low-to-mid-end Windows systems reduce background resource contention and frame-time stuttering during gaming sessions without forcing users to close their open workspaces or browser tabs. It also includes built-in system diagnostics to verify kernel-level anti-cheat compatibility (such as Riot Vanguard) and repair common service errors.

## Quick Download & Usage (For Users)
You do not need Python or a C++ compiler installed to use this tool:
1. Go to the **[Releases](https://github.com)** page and download the `.zip` archive.
2. **Extract the entire folder** (keep `GameBooster.exe` and the `_internal` folder together in the same directory).
3. Double-click **`GameBooster.exe`** and accept the Administrator prompt.

> **Note on Windows Defender / SmartScreen:** Because this executable is unsigned and uses low-level Win32 API calls (`OpenProcess`, `EmptyWorkingSet`, `NtSuspendProcess`) to trim memory and suspend background processes, antivirus software may occasionally flag it as a false positive. The complete source code is open in this repository for full inspection or manual compilation.

## Key Features
- **Live Hardware Telemetry:** Real-time CPU and RAM usage monitoring powered by `psutil`.
- **On-Demand & Periodic RAM Cleanup:** Uses `EmptyWorkingSet` (`psapi.h`) to trim inactive working sets from background processes on demand or automatically every **3 minutes** during gameplay.
- **Process Priority Elevation:** Sets the target game's CPU scheduling priority to `HIGH_PRIORITY_CLASS`.
- **Process Freezing (Suspend / Resume):** Leverages Windows kernel functions (`NtSuspendProcess` and `NtResumeProcess` via `ntdll.dll`) to freeze resource-heavy background apps (such as browsers or launchers) at 0% CPU usage while gaming, safely resuming them upon exit.
- **Auto-Boost Mode:** Automatically detects and optimizes a selected game executable as soon as it is launched.
- **Quick Process Scrolling:** Hover over the process selector dropdown and use the **mouse wheel** to cycle rapidly through active user applications.
- **Anti-Cheat & Security Diagnostics:** Verifies **UEFI Secure Boot**, **TPM 2.0**, and **Riot Vanguard (`vgc`)** service states (`VAN 9001/9003`), with one-click repair for `VAN 57 / 84` errors.
- **System Safety Exclusions:** Filters out critical and protected Windows processes to prevent system instability.

## What's New in v1.1.0
- **Periodic RAM Cleanup:** Added an automated 3-minute background timer to periodically trim working sets during extended gaming sessions.
- **Vanguard & Boot Security Diagnostics:** Added a dedicated tab to scan TPM 2.0, Secure Boot, and repair the Vanguard (`vgc`) service.
- **Mouse Wheel Process Navigation:** Added direct mouse wheel scrolling on the process selector box for faster target selection.

## Tech Stack
- **Core Engine:** C++17, Win32 API (`windows.h`, `tlhelp32.h`, `psapi.h`, `ntdll.dll`)
- **UI & Automation:** Python 3.12, CustomTkinter, psutil, ctypes
- **Compiler & Packaging:** MinGW-w64 (`g++`), PyInstaller (custom-built bootloader)

## Project Structure
- `booster_dll.cpp` - Low-level C++ Win32 engine (compiled into `booster.dll`)
- `booster.cpp` - Standalone CLI prototype
- `app.py` - Python GUI, live hardware monitor, diagnostics, and DLL controller
- `icon.ico` - Custom application icon
- `README.md` - Project documentation

## Build Instructions (From Source)

1. Compile the C++ DLL engine (x64 Release):
   `g++ -O3 -m64 -shared booster_dll.cpp -o booster.dll -lpsapi`

2. Install Python dependencies:
   `pip install customtkinter psutil pyinstaller`

3. Run the application directly:
   `python app.py`

4. Package into a standalone Windows directory bundle:
   `pyinstaller --noconfirm --onedir --windowed --uac-admin --icon="icon.ico" --name "GameBooster" --add-data "booster.dll;." --add-data "icon.ico;." app.py`

## Disclaimer
This tool optimizes resource allocation by trimming working sets, adjusting process priorities, and suspending background tasks. While it improves frame stability and frees physical RAM, it cannot bypass hardware requirements such as minimum GPU architecture or VRAM limits.

---
*Rocket icon made by Magnific from flaticon.com*
