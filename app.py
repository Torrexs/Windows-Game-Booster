import ctypes
import os
import sys
import psutil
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
    "nvdisplay.container.exe", "nvcontainer.exe", "gamebooster.exe"
}

# 3. UI Configuration
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class GameBoosterApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Game Booster Engine")
        self.geometry("450x515")
        self.resizable(False, False)
        # Set window and taskbar icon
        icon_path = os.path.join(base_path, "icon.ico")
        if os.path.exists(icon_path):
            self.iconbitmap(icon_path)        
        self.suspended_apps = set()
        self.auto_boosted_pids = set()

        # Title
        self.lbl_title = ctk.CTkLabel(self, text="SYSTEM PERFORMANCE BOOSTER", font=("Segoe UI", 18, "bold"))
        self.lbl_title.pack(pady=(20, 12))

        # Live Hardware Monitor Frame
        self.monitor_frame = ctk.CTkFrame(self, fg_color="#1E1E1E", corner_radius=10)
        self.monitor_frame.pack(padx=25, pady=5, fill="x")

        self.lbl_cpu = ctk.CTkLabel(self.monitor_frame, text="CPU Usage: 0%", font=("Segoe UI", 13))
        self.lbl_cpu.pack(anchor="w", padx=15, pady=(10, 2))
        self.bar_cpu = ctk.CTkProgressBar(self.monitor_frame, height=8)
        self.bar_cpu.pack(padx=15, pady=(0, 10), fill="x")

        self.lbl_ram = ctk.CTkLabel(self.monitor_frame, text="RAM Usage: 0% (0.0 / 0.0 GB)", font=("Segoe UI", 13))
        self.lbl_ram.pack(anchor="w", padx=15, pady=(5, 2))
        self.bar_ram = ctk.CTkProgressBar(self.monitor_frame, height=8)
        self.bar_ram.pack(padx=15, pady=(0, 15), fill="x")

        # Process Selector Row
        self.selector_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.selector_frame.pack(padx=25, pady=(15, 8), fill="x")

        self.combo_processes = ctk.CTkComboBox(
            self.selector_frame, 
            values=["Scanning processes..."], 
            height=36,
            font=("Segoe UI", 12)
        )
        self.combo_processes.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.btn_refresh = ctk.CTkButton(
            self.selector_frame, 
            text="Refresh", 
            width=80, 
            height=36, 
            fg_color="#2B2B2B", 
            hover_color="#3A3A3A",
            command=self.refresh_process_list
        )
        self.btn_refresh.pack(side="right")

        # Auto-Boost Switch
        self.switch_auto = ctk.CTkSwitch(
            self, 
            text="Auto-Boost Selected Game When Launched", 
            font=("Segoe UI", 12)
        )
        self.switch_auto.pack(padx=25, pady=(4, 10), anchor="w")

        # Main Boost Button
        self.btn_boost = ctk.CTkButton(self, text="OPTIMIZE SELECTED GAME & RAM", font=("Segoe UI", 13, "bold"), height=40, command=self.run_game_boost)
        self.btn_boost.pack(padx=25, pady=5, fill="x")

        # Clean RAM Only Button
        self.btn_clean_ram = ctk.CTkButton(self, text="Clean Background RAM Only", fg_color="#2B2B2B", hover_color="#3A3A3A", height=32, command=self.run_ram_only)
        self.btn_clean_ram.pack(padx=25, pady=5, fill="x")

        # Process Freeze / Unfreeze Row
        self.freeze_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.freeze_frame.pack(padx=25, pady=(10, 5), fill="x")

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

        # Status Label
        self.lbl_status = ctk.CTkLabel(self, text="Ready (Admin Mode Active)", text_color="#888888", font=("Segoe UI", 12))
        self.lbl_status.pack(pady=(12, 10))

        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Initialize
        self.refresh_process_list()
        self.update_stats()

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

        # Check Auto-Boost if switch is ON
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
                                    self.lbl_status.configure(text=f"Auto-Boosted {target} (PID {pid})!", text_color="#61AFEF")
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue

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
            self.lbl_status.configure(text=f"Boosted {target} | RAM freed in {cleaned} processes.", text_color="#98C379")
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
        if self.suspended_apps:
            self.unfreeze_all_apps()
        self.destroy()

if __name__ == "__main__":
    app = GameBoosterApp()
    app.mainloop()
