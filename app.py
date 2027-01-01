import ctypes
import json
import os
import sys
import subprocess
import tempfile
import threading
import psutil
import pystray
from PIL import Image
import customtkinter as ctk

# 1. Auto-request Administrator privileges on Windows
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

if not is_admin():
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
    sys.exit()

# 2. Load the C++ DLL (compatible with PyInstaller bundle)
base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
app_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
config_path = os.path.join(app_dir, "config.json")
AUTOSTART_TASK_NAME = "GameBoosterAutoStart"

dll_path = os.path.join(base_path, "booster.dll")
booster_dll = ctypes.CDLL(dll_path)

booster_dll.BoostGame.argtypes = [ctypes.c_wchar_p]
booster_dll.BoostGame.restype = ctypes.c_int

booster_dll.FreeBackgroundMemory.argtypes = [ctypes.c_ulong]
booster_dll.FreeBackgroundMemory.restype = ctypes.c_int

booster_dll.SuspendProcessByName.argtypes = [ctypes.c_wchar_p]
booster_dll.SuspendProcessByName.restype = ctypes.c_int

booster_dll.ResumeProcessByName.argtypes = [ctypes.c_wchar_p]
booster_dll.ResumeProcessByName.restype = ctypes.c_int

booster_dll.EnableDebugPrivileges.restype = ctypes.c_bool

# Expanded safety list: hides critical & protected Windows services
SYSTEM_EXCLUSIONS = {
    "system", "system idle process", "registry", "smss.exe", "csrss.exe",
    "wininit.exe", "services.exe", "lsass.exe", "svchost.exe", "fontdrvhost.exe",
    "winlogon.exe", "dwm.exe", "memory compression", "memcompression", "spoolsv.exe",
    "taskhostw.exe", "sihost.exe", "ctfmon.exe", "runtimebroker.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe",
    "explorer.exe", "python.exe", "conhost.exe", "windowsterminal.exe", "openconsole.exe",
    "msmpeng.exe", "mpdefendercoreservice.exe", "securityhealthservice.exe", "nissrv.exe",
    "audiodg.exe", "wmiprvse.exe", "searchindexer.exe", "searchprotocolhost.exe",
    "nvdisplay.container.exe", "nvcontainer.exe", "gamebooster.exe", "taskmgr.exe"
}

# 3. UI Configuration
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class GameBoosterApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Game Booster Engine v1.2")
        self.geometry("470x575")
        self.resizable(False, False)

        # Set window and taskbar icon
        self.icon_path = os.path.join(base_path, "icon.ico")
        if os.path.exists(self.icon_path):
            self.iconbitmap(self.icon_path)

        self.suspended_apps = set()
        self.auto_boosted_pids = set()
        self.tray_icon = None
        self.tray_image = None
        self._exiting = False
        self.config = self.load_config()
        
        # Periodic RAM cleaner state (180 seconds = 3 minutes)
        self.ram_clean_interval = 180
        self.ram_clean_counter = 0

        # Title
        self.lbl_title = ctk.CTkLabel(self, text="SYSTEM PERFORMANCE BOOSTER", font=("Segoe UI", 18, "bold"))
        self.lbl_title.pack(pady=(12, 6))

        # Tabview Container
        self.tabview = ctk.CTkTabview(self, width=430, height=460, corner_radius=10)
        self.tabview.pack(padx=20, pady=(0, 4), fill="both", expand=True)

        self.tab_booster = self.tabview.add("Game Booster")
        self.tab_vanguard = self.tabview.add("Vanguard")
        self.tab_settings = self.tabview.add("Settings")

        # Build tabs
        self.setup_booster_tab()
        self.setup_vanguard_tab()
        self.setup_settings_tab()

        # Global Status Label at the bottom
        self.lbl_status = ctk.CTkLabel(self, text="Ready (Admin Mode Active)", text_color="#888888", font=("Segoe UI", 12))
        self.lbl_status.pack(pady=(4, 10))

        self.sync_settings_state()
        self.tray_image = self._load_tray_image()

        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Initialize loops
        self.refresh_process_list()
        self.update_stats()

    # ==========================================
    # TAB 1: GAME BOOSTER (Original + Periodic)
    # ==========================================
    def setup_booster_tab(self):
        # Live Hardware Monitor Frame
        self.monitor_frame = ctk.CTkFrame(self.tab_booster, fg_color="#1E1E1E", corner_radius=10)
        self.monitor_frame.pack(padx=10, pady=(6, 4), fill="x")

        self.lbl_cpu = ctk.CTkLabel(self.monitor_frame, text="CPU Usage: 0%", font=("Segoe UI", 13))
        self.lbl_cpu.pack(anchor="w", padx=15, pady=(10, 2))
        self.bar_cpu = ctk.CTkProgressBar(self.monitor_frame, height=8)
        self.bar_cpu.pack(padx=15, pady=(0, 10), fill="x")

        self.lbl_ram = ctk.CTkLabel(self.monitor_frame, text="RAM Usage: 0% (0.0 / 0.0 GB)", font=("Segoe UI", 13))
        self.lbl_ram.pack(anchor="w", padx=15, pady=(5, 2))
        self.bar_ram = ctk.CTkProgressBar(self.monitor_frame, height=8)
        self.bar_ram.pack(padx=15, pady=(0, 12), fill="x")

        # Process Selector Row
        self.selector_frame = ctk.CTkFrame(self.tab_booster, fg_color="transparent")
        self.selector_frame.pack(padx=10, pady=(6, 4), fill="x")

        self.combo_processes = ctk.CTkComboBox(
            self.selector_frame, 
            values=["Scanning processes..."], 
            height=35,
            font=("Segoe UI", 12)
        )
        self.combo_processes.pack(side="left", fill="x", expand=True, padx=(0, 8))

        # Bind mouse wheel to scroll through processes directly on the ComboBox
        self.combo_processes.bind("<MouseWheel>", self.on_combo_scroll)
        self.combo_processes._entry.bind("<MouseWheel>", self.on_combo_scroll)
        self.combo_processes._canvas.bind("<MouseWheel>", self.on_combo_scroll)

        self.btn_refresh = ctk.CTkButton(
            self.selector_frame, 
            text="Refresh", 
            width=75, 
            height=35, 
            fg_color="#2B2B2B", 
            hover_color="#3A3A3A",
            command=self.refresh_process_list
        )
        self.btn_refresh.pack(side="right")

        # Switches (Auto-Boost + Periodic RAM Clean)
        self.switch_auto = ctk.CTkSwitch(
            self.tab_booster, 
            text="Auto-Boost Selected Game When Launched", 
            font=("Segoe UI", 12)
        )
        self.switch_auto.pack(padx=10, pady=(4, 4), anchor="w")

        self.switch_periodic = ctk.CTkSwitch(
            self.tab_booster, 
            text="Auto-Clean RAM Every 3 Minutes While Gaming", 
            font=("Segoe UI", 12)
        )
        self.switch_periodic.pack(padx=10, pady=(2, 6), anchor="w")

        # Main Boost Button
        self.btn_boost = ctk.CTkButton(self.tab_booster, text="OPTIMIZE SELECTED GAME & RAM", font=("Segoe UI", 13, "bold"), height=38, command=self.run_game_boost)
        self.btn_boost.pack(padx=10, pady=4, fill="x")

        # Process Freeze / Unfreeze Row
        self.freeze_frame = ctk.CTkFrame(self.tab_booster, fg_color="transparent")
        self.freeze_frame.pack(padx=10, pady=(6, 4), fill="x")

        self.btn_freeze = ctk.CTkButton(
            self.freeze_frame,
            text="Freeze Selected App",
            fg_color="#8A3B3B",
            hover_color="#A64646",
            height=34,
            command=self.freeze_selected_app
        )
        self.btn_freeze.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_unfreeze = ctk.CTkButton(
            self.freeze_frame,
            text="Unfreeze All (0)",
            fg_color="#2E6B4E",
            hover_color="#398561",
            height=34,
            command=self.unfreeze_all_apps
        )
        self.btn_unfreeze.pack(side="right", fill="x", expand=True, padx=(6, 0))

        # Clean RAM Only Button
        self.btn_clean_ram = ctk.CTkButton(
            self.tab_booster,
            text="Clean Background RAM Only",
            fg_color="#363636",
            hover_color="#454545",
            text_color="#E6E6E6",
            height=32,
            command=self.run_ram_only
        )
        self.btn_clean_ram.pack(padx=10, pady=4, fill="x")

        # System Cleanup Row
        self.utils_frame = ctk.CTkFrame(self.tab_booster, fg_color="transparent")
        self.utils_frame.pack(padx=10, pady=(4, 4), fill="x")
        self.utils_frame.grid_columnconfigure((0, 1), weight=1, uniform="utils")

        self.btn_clean_temp = ctk.CTkButton(
            self.utils_frame,
            text="Clean Temp Files",
            fg_color="#363636",
            hover_color="#454545",
            text_color="#E6E6E6",
            height=32,
            command=self.run_clean_temp
        )
        self.btn_clean_temp.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.btn_clean_dns = ctk.CTkButton(
            self.utils_frame,
            text="Flush DNS",
            fg_color="#363636",
            hover_color="#454545",
            text_color="#E6E6E6",
            height=32,
            command=self.run_flush_dns
        )
        self.btn_clean_dns.grid(row=0, column=1, sticky="ew", padx=(6, 0))

    def run_clean_temp(self):
        self.btn_clean_temp.configure(state="disabled")
        self.lbl_status.configure(text="Cleaning temporary files...", text_color="#61AFEF")
        threading.Thread(target=self._clean_temp_worker, daemon=True).start()

    def _clean_temp_worker(self):
        temp_folders = [
            tempfile.gettempdir(),
            r"C:\Windows\Temp",
            r"C:\Windows\Prefetch",
        ]
        meipass_dir = getattr(sys, '_MEIPASS', None)
        protected_prefix = os.path.normcase(os.path.abspath(meipass_dir)) if meipass_dir else None
        freed_bytes = 0

        for folder in temp_folders:
            if not folder or not os.path.isdir(folder):
                continue
            for root, dirs, files in os.walk(folder, topdown=False):
                if protected_prefix:
                    norm_root = os.path.normcase(os.path.abspath(root))
                    if norm_root == protected_prefix or norm_root.startswith(protected_prefix + os.sep):
                        continue
                for file_name in files:
                    file_path = os.path.join(root, file_name)
                    try:
                        size = os.path.getsize(file_path)
                    except OSError:
                        size = 0
                    try:
                        os.remove(file_path)
                        freed_bytes += size
                    except OSError:
                        continue
                for dir_name in dirs:
                    dir_path = os.path.join(root, dir_name)
                    if protected_prefix:
                        norm_dir = os.path.normcase(os.path.abspath(dir_path))
                        if norm_dir == protected_prefix or norm_dir.startswith(protected_prefix + os.sep):
                            continue
                    try:
                        os.rmdir(dir_path)
                    except OSError:
                        continue

        freed_mb = freed_bytes / (1024 * 1024)
        self.after(0, self._on_clean_temp_done, freed_mb)

    def _on_clean_temp_done(self, freed_mb):
        self.btn_clean_temp.configure(state="normal")
        self.lbl_status.configure(text=f"Temp cleanup complete: {freed_mb:.1f} MB freed", text_color="#98C379")

    def run_flush_dns(self):
        self.btn_clean_dns.configure(state="disabled")
        self.lbl_status.configure(text="Flushing DNS cache...", text_color="#61AFEF")
        threading.Thread(target=self._flush_dns_worker, daemon=True).start()

    def _flush_dns_worker(self):
        try:
            res = subprocess.run(
                ["ipconfig", "/flushdns"],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            success = res.returncode == 0
        except Exception:
            success = False

        self.after(0, self._on_flush_dns_done, success)

    def _on_flush_dns_done(self, success):
        self.btn_clean_dns.configure(state="normal")
        if success:
            self.lbl_status.configure(text="DNS resolver cache flushed successfully", text_color="#98C379")
        else:
            self.lbl_status.configure(text="Failed to flush DNS cache.", text_color="#E06C75")

    def on_combo_scroll(self, event):
        values = self.combo_processes._values
        if not values or len(values) <= 1:
            return "break"

        current = self.combo_processes.get()
        try:
            idx = values.index(current)
        except ValueError:
            idx = 0

        if event.delta < 0:
            # Scroll down -> next item
            new_idx = min(idx + 1, len(values) - 1)
        else:
            # Scroll up -> previous item
            new_idx = max(idx - 1, 0)

        self.combo_processes.set(values[new_idx])
        return "break"

    # ==========================================
    # TAB 2: VANGUARD & SYSTEM COMPATIBILITY
    # ==========================================
    def setup_vanguard_tab(self):
        self.lbl_vg_info = ctk.CTkLabel(
            self.tab_vanguard, 
            text="Diagnose TPM 2.0 / Secure Boot (VAN 9001/9003)\nand repair Vanguard service errors (VAN 57 / 84).",
            font=("Segoe UI", 12),
            text_color="#CCCCCC",
            justify="center"
        )
        self.lbl_vg_info.pack(pady=(12, 12))

        # Status Cards Frame
        self.vg_card = ctk.CTkFrame(self.tab_vanguard, fg_color="#1E1E1E", corner_radius=10)
        self.vg_card.pack(padx=10, pady=5, fill="x")

        self.lbl_sb_status = ctk.CTkLabel(self.vg_card, text="UEFI Secure Boot:   Not Scanned", font=("Segoe UI", 13, "bold"))
        self.lbl_sb_status.pack(anchor="w", padx=15, pady=(12, 6))

        self.lbl_tpm_status = ctk.CTkLabel(self.vg_card, text="TPM 2.0 Module:      Not Scanned", font=("Segoe UI", 13, "bold"))
        self.lbl_tpm_status.pack(anchor="w", padx=15, pady=6)

        self.lbl_vgc_status = ctk.CTkLabel(self.vg_card, text="Vanguard (vgc):       Not Scanned", font=("Segoe UI", 13, "bold"))
        self.lbl_vgc_status.pack(anchor="w", padx=15, pady=(6, 12))

        # Scan Button
        self.btn_scan_vg = ctk.CTkButton(
            self.tab_vanguard, 
            text="RUN SYSTEM & VANGUARD SCAN", 
            font=("Segoe UI", 13, "bold"), 
            height=38, 
            command=self.run_vanguard_scan
        )
        self.btn_scan_vg.pack(padx=10, pady=(15, 6), fill="x")

        # Repair Button (Fixes VAN 57 & VAN 84)
        self.btn_fix_vg = ctk.CTkButton(
            self.tab_vanguard, 
            text="Repair Vanguard Service (Fix VAN 57 / 84)", 
            fg_color="#2E6B4E", 
            hover_color="#398561", 
            height=36, 
            command=self.repair_vanguard_service
        )
        self.btn_fix_vg.pack(padx=10, pady=6, fill="x")

    def run_vanguard_scan(self):
        self.lbl_status.configure(text="Scanning hardware & Vanguard service...", text_color="#61AFEF")
        self.update_idletasks()

        # 1. Secure Boot Check
        try:
            sb = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Confirm-SecureBootUEFI"],
                stderr=subprocess.DEVNULL, text=True, creationflags=subprocess.CREATE_NO_WINDOW
            ).strip()
            if sb == "True":
                self.lbl_sb_status.configure(text="UEFI Secure Boot:   Enabled (OK)", text_color="#98C379")
            else:
                self.lbl_sb_status.configure(text="UEFI Secure Boot:   Disabled (Enable in BIOS)", text_color="#E06C75")
        except Exception:
            self.lbl_sb_status.configure(text="UEFI Secure Boot:   Legacy BIOS / Unsupported", text_color="#E06C75")

        # 2. TPM Check
        try:
            tpm = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "(Get-Tpm).TpmPresent"],
                stderr=subprocess.DEVNULL, text=True, creationflags=subprocess.CREATE_NO_WINDOW
            ).strip()
            if tpm == "True":
                self.lbl_tpm_status.configure(text="TPM 2.0 Module:      Detected (OK)", text_color="#98C379")
            else:
                self.lbl_tpm_status.configure(text="TPM 2.0 Module:      Not Detected / Disabled", text_color="#E06C75")
        except Exception:
            self.lbl_tpm_status.configure(text="TPM 2.0 Module:      Unavailable", text_color="#E06C75")

        # 3. Vanguard vgc Service Check
        sc = subprocess.run(["sc", "query", "vgc"], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if "RUNNING" in sc.stdout:
            self.lbl_vgc_status.configure(text="Vanguard (vgc):       Running (OK)", text_color="#98C379")
        elif "STOPPED" in sc.stdout:
            self.lbl_vgc_status.configure(text="Vanguard (vgc):       Stopped (Causes VAN 57/84)", text_color="#E5C07B")
        else:
            self.lbl_vgc_status.configure(text="Vanguard (vgc):       Not Installed", text_color="#888888")

        self.lbl_status.configure(text="System & Vanguard scan completed.", text_color="#98C379")

    def repair_vanguard_service(self):
        # Delete corrupted boot status file if present
        boot_status = r"C:\Windows\vgkbootstatus.dat"
        if os.path.exists(boot_status):
            try:
                os.remove(boot_status)
            except Exception:
                pass

        # Set service startup type and start vgc
        subprocess.run(["sc", "config", "vgc", "start=", "demand"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        res = subprocess.run(["sc", "start", "vgc"], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)

        if res.returncode == 0 or "ALREADY_RUNNING" in res.stdout or "ALREADY_RUNNING" in res.stderr:
            self.lbl_status.configure(text="Vanguard (vgc) started & cache cleared!", text_color="#98C379")
        else:
            self.lbl_status.configure(text="Could not start vgc (Vanguard may not be installed).", text_color="#E06C75")

        self.run_vanguard_scan()

    # ==========================================
    # TAB 3: SETTINGS
    # ==========================================
    def setup_settings_tab(self):
        self.lbl_settings_info = ctk.CTkLabel(
            self.tab_settings,
            text="Configure application behavior and startup preferences.",
            font=("Segoe UI", 12),
            text_color="#CCCCCC",
            justify="center"
        )
        self.lbl_settings_info.pack(pady=(12, 12))

        self.settings_card = ctk.CTkFrame(self.tab_settings, fg_color="#1E1E1E", corner_radius=10)
        self.settings_card.pack(padx=10, pady=5, fill="x")

        self.switch_tray = ctk.CTkSwitch(
            self.settings_card,
            text="Minimize to system tray on close",
            font=("Segoe UI", 13)
        )
        self.switch_tray.pack(anchor="w", padx=15, pady=(16, 10))
        self.switch_tray.deselect()

        self.switch_startup = ctk.CTkSwitch(
            self.settings_card,
            text="Start automatically with Windows",
            font=("Segoe UI", 13)
        )
        self.switch_startup.pack(anchor="w", padx=15, pady=(10, 16))
        self.switch_startup.deselect()

    def load_config(self):
        defaults = {
            "minimize_to_tray": False,
            "start_with_windows": False,
        }
        if not os.path.exists(config_path):
            return defaults
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {
                    "minimize_to_tray": bool(data.get("minimize_to_tray", False)),
                    "start_with_windows": bool(data.get("start_with_windows", False)),
                }
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return defaults

    def save_config(self):
        try:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2)
            return True
        except OSError:
            return False

    def is_autostart_task_present(self):
        try:
            res = subprocess.run(
                ["schtasks", "/Query", "/TN", AUTOSTART_TASK_NAME],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return res.returncode == 0
        except Exception:
            return False

    def sync_settings_state(self):
        if self.config.get("minimize_to_tray", False):
            self.switch_tray.select()
        else:
            self.switch_tray.deselect()

        task_exists = self.is_autostart_task_present()
        if task_exists:
            self.switch_startup.select()
        else:
            self.switch_startup.deselect()

        if self.config.get("start_with_windows", False) != task_exists:
            self.config["start_with_windows"] = task_exists
            self.save_config()

        self.switch_tray.configure(command=self.toggle_minimize_to_tray)
        self.switch_startup.configure(command=self.toggle_startup)

    def toggle_minimize_to_tray(self):
        enabled = self.switch_tray.get() == 1
        self.config["minimize_to_tray"] = enabled
        if self.save_config():
            state_txt = "enabled" if enabled else "disabled"
            self.lbl_status.configure(text=f"Minimize to system tray {state_txt}.", text_color="#98C379")
        else:
            self.lbl_status.configure(text="Failed to save settings to config.json.", text_color="#E06C75")

    def toggle_startup(self):
        enable = self.switch_startup.get() == 1

        if enable:
            if not getattr(sys, 'frozen', False):
                self.switch_startup.deselect()
                self.config["start_with_windows"] = False
                self.save_config()
                self.lbl_status.configure(
                    text="Auto-start is only available in the compiled .exe.",
                    text_color="#E5C07B"
                )
                return

            try:
                res = subprocess.run(
                    [
                        "schtasks", "/Create",
                        "/TN", AUTOSTART_TASK_NAME,
                        "/TR", f'"{sys.executable}"',
                        "/SC", "ONLOGON",
                        "/RL", "HIGHEST",
                        "/F"
                    ],
                    capture_output=True,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                if res.returncode == 0:
                    self.config["start_with_windows"] = True
                    self.save_config()
                    self.lbl_status.configure(text="Auto-start with Windows enabled.", text_color="#98C379")
                else:
                    self.switch_startup.deselect()
                    self.config["start_with_windows"] = False
                    self.save_config()
                    self.lbl_status.configure(text="Failed to create auto-start task.", text_color="#E06C75")
            except Exception:
                self.switch_startup.deselect()
                self.config["start_with_windows"] = False
                self.save_config()
                self.lbl_status.configure(text="Failed to create auto-start task.", text_color="#E06C75")
        else:
            try:
                res = subprocess.run(
                    ["schtasks", "/Delete", "/TN", AUTOSTART_TASK_NAME, "/F"],
                    capture_output=True,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                removed = (res.returncode == 0) or (not self.is_autostart_task_present())
            except Exception:
                removed = False

            if removed:
                self.config["start_with_windows"] = False
                self.save_config()
                self.lbl_status.configure(text="Auto-start with Windows disabled.", text_color="#98C379")
            else:
                self.switch_startup.select()
                self.config["start_with_windows"] = True
                self.save_config()
                self.lbl_status.configure(text="Failed to remove auto-start task.", text_color="#E06C75")

    def _log_tray_error(self, message):
        log_path = os.path.join(app_dir, "tray_error.log")
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(message + "\n")
        except OSError:
            pass

    def _load_tray_image(self):
        candidates = [self.icon_path]
        fallback_path = os.path.join(app_dir, "icon.ico")
        if os.path.normcase(os.path.abspath(fallback_path)) != os.path.normcase(os.path.abspath(self.icon_path)):
            candidates.append(fallback_path)

        errors = []
        for candidate in candidates:
            if not os.path.exists(candidate):
                errors.append(f"Missing icon file: {candidate}")
                continue
            try:
                with Image.open(candidate) as img:
                    return img.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
            except Exception as exc:
                errors.append(f"Failed loading {candidate}: {exc}")

        self._log_tray_error(" | ".join(errors) if errors else "Unknown tray icon loading error.")
        return None

    def hide_to_tray(self):
        if self.tray_icon is not None:
            self.withdraw()
            return

        image = self.tray_image or self._load_tray_image()
        if image is None:
            self.lbl_status.configure(
                text="Could not load icon.ico for tray (see tray_error.log).",
                text_color="#E06C75"
            )
            self.iconify()
            return

        self.tray_image = image
        self.withdraw()

        def on_show(icon, item):
            icon.stop()
            self.after(0, self.show_from_tray)

        def on_exit(icon, item):
            icon.stop()
            self.after(0, self.force_exit)

        menu = pystray.Menu(
            pystray.MenuItem("Show Game Booster", on_show, default=True),
            pystray.MenuItem("Exit", on_exit),
        )
        self.tray_icon = pystray.Icon(
            "GameBoosterEngine",
            image,
            "Game Booster Engine",
            menu
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def show_from_tray(self):
        self.tray_icon = None
        self.deiconify()
        self.lift()
        self.focus_force()

    def force_exit(self):
        self._exiting = True
        if self.tray_icon is not None:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
            self.tray_icon = None
        if self.suspended_apps:
            self.unfreeze_all_apps()
        self.destroy()

    # ==========================================
    # CORE LOGIC & TIMERS
    # ==========================================
    def refresh_process_list(self):
        process_dict = {}

        for proc in psutil.process_iter(['name', 'memory_info']):
            try:
                name = proc.info['name']
                if not name or name.lower() in SYSTEM_EXCLUSIONS:
                    continue
                mem_mb = proc.info['memory_info'].rss / (1024 * 1024)
                process_dict[name] = process_dict.get(name, 0) + mem_mb
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        sorted_procs = sorted(process_dict.items(), key=lambda item: item[1], reverse=True)
        formatted_list = [f"{name} ({mem:.0f} MB)" for name, mem in sorted_procs[:30]]

        if formatted_list:
            self.combo_processes.configure(values=formatted_list)
            self.combo_processes.set(formatted_list[0])
        else:
            self.combo_processes.configure(values=["No user apps found"])
            self.combo_processes.set("No user apps found")

    def update_stats(self):
        cpu_pct = psutil.cpu_percent()
        ram = psutil.virtual_memory()
        used_gb = ram.used / (1024 ** 3)
        total_gb = ram.total / (1024 ** 3)

        self.lbl_cpu.configure(text=f"CPU Usage: {cpu_pct:.1f}%")
        self.bar_cpu.set(cpu_pct / 100.0)

        self.lbl_ram.configure(text=f"RAM Usage: {ram.percent:.1f}% ({used_gb:.1f} / {total_gb:.1f} GB)")
        self.bar_ram.set(ram.percent / 100.0)

        # 1. Check Auto-Boost if switch is ON
        if self.switch_auto.get() == 1:
            target = self.get_selected_exe()
            if target:
                for proc in psutil.process_iter(['pid', 'name']):
                    try:
                        if proc.info['name'] and proc.info['name'].lower() == target.lower():
                            pid = proc.info['pid']
                            if pid not in self.auto_boosted_pids:
                                cleaned = booster_dll.BoostGame(target)
                                if cleaned >= 0:
                                    self.auto_boosted_pids.add(pid)
                                    self.switch_periodic.select() # Auto-enable periodic RAM clean
                                    self.lbl_status.configure(text=f"Auto-Boosted {target} (PID {pid})!", text_color="#61AFEF")
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue

        # 2. Check Periodic RAM Clean (Every 3 minutes = 180 seconds)
        if self.switch_periodic.get() == 1:
            self.ram_clean_counter += 1
            if self.ram_clean_counter >= self.ram_clean_interval:
                self.ram_clean_counter = 0
                booster_dll.EnableDebugPrivileges()
                cleaned = booster_dll.FreeBackgroundMemory(0)
                self.lbl_status.configure(text=f"Auto-Cleaned RAM ({cleaned} processes trimmed).", text_color="#98C379")
        else:
            self.ram_clean_counter = 0

        self.after(1000, self.update_stats)

    def get_selected_exe(self):
        selection = self.combo_processes.get().strip()
        if not selection or selection == "No user apps found":
            return None
        return selection.split(" (")[0].strip()

    def run_game_boost(self):
        target = self.get_selected_exe()
        if not target:
            self.lbl_status.configure(text="Select a valid process first.", text_color="#E06C75")
            return

        cleaned = booster_dll.BoostGame(target)
        if cleaned == -1:
            self.lbl_status.configure(text=f"Process '{target}' not found.", text_color="#E06C75")
        else:
            # Automatically turn on periodic RAM clean when boosting a game
            self.switch_periodic.select()
            self.ram_clean_counter = 0
            self.lbl_status.configure(text=f"Boosted {target} | Periodic RAM clean ON.", text_color="#98C379")
            self.refresh_process_list()

    def run_ram_only(self):
        booster_dll.EnableDebugPrivileges()
        cleaned = booster_dll.FreeBackgroundMemory(0)
        self.lbl_status.configure(text=f"RAM freed across {cleaned} background processes.", text_color="#98C379")
        self.refresh_process_list()

    def freeze_selected_app(self):
        target = self.get_selected_exe()
        if not target:
            self.lbl_status.configure(text="Select a valid app to freeze.", text_color="#E06C75")
            return

        count = booster_dll.SuspendProcessByName(target)
        if count > 0:
            self.suspended_apps.add(target)
            self.btn_unfreeze.configure(text=f"Unfreeze All ({len(self.suspended_apps)})")
            booster_dll.FreeBackgroundMemory(0)
            self.lbl_status.configure(text=f"Frozen {target} ({count} instances) & freed RAM.", text_color="#E5C07B")
            self.refresh_process_list()
        else:
            self.lbl_status.configure(text=f"Could not freeze {target} (Protected or closed).", text_color="#E06C75")

    def unfreeze_all_apps(self):
        if not self.suspended_apps:
            self.lbl_status.configure(text="No frozen apps to resume.", text_color="#888888")
            return

        total_resumed = 0
        for app_name in list(self.suspended_apps):
            resumed = booster_dll.ResumeProcessByName(app_name)
            if resumed > 0:
                total_resumed += resumed
            self.suspended_apps.remove(app_name)

        self.btn_unfreeze.configure(text="Unfreeze All (0)")
        self.lbl_status.configure(text=f"Resumed all frozen apps ({total_resumed} processes).", text_color="#98C379")

    def on_closing(self):
        if not self._exiting and self.switch_tray.get() == 1:
            self.hide_to_tray()
        else:
            self.force_exit()

if __name__ == "__main__":
    app = GameBoosterApp()
    app.mainloop()
