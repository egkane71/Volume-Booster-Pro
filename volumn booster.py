import asyncio
import atexit
import ctypes
from ctypes import cast, POINTER, wintypes
import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import comtypes
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume, IAudioMeterInformation

try:
    import pystray
    from PIL import Image, ImageDraw, ImageTk
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    )
    HAS_WINRT = True
except ImportError:
    HAS_WINRT = False


APP_VERSION = "1.3.4"
APP_TITLE = "Volume Booster Pro — Spatial & Studio DSP"
MUTEX_NAME = "Global\\VolumeBoosterPro_SingleInstance_Mutex"
WINDOW_FIND_TITLE = "Volume Booster Pro"


ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def get_bundled_asset_path(filename):
    """Resolves bundled icon/asset files both in dev mode and inside PyInstaller --onefile."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


ACOUSTIC_ENVIRONMENTS = [
    "None",
    "Car Cabin",
    "Studio",
    "Bathroom (Tile)",
    "Hallway (Corridor)",
    "Cinema",
    "Concert Hall",
    "Arena / Stadium",
    "Cathedral",
    "Underwater",
]


DEFAULT_APP_PROFILES = {
    "spotify.exe": "Poly BT700 Music",
    "vlc.exe": "Late Night Cinema",
}

DEFAULT_IGNORED_APPS = [
    "skydimo-core.exe",
    "wallpaper32.exe",
    "wallpaper64.exe",
    "icue.exe",
    "lghub_agent.exe",
    "nvcontainer.exe",
    "audiodg.exe",
]


DEFAULT_PRESETS = {
    "Default Flat": {
        "boost_vol": 100,
        "bass_boost": 0,
        "stereo_width": 100,
        "crossfeed": 0,
        "distance": 0,
        "elevation": 0,
        "center_focus": 0,
        "room_mode": "None",
        "room_intensity": 100,
        "eq_gains": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    },
    "Poly BT700 Music": {
        "boost_vol": 140,
        "bass_boost": 75,
        "stereo_width": 135,
        "crossfeed": 20,
        "distance": 10,
        "elevation": 25,
        "center_focus": 15,
        "room_mode": "Studio",
        "room_intensity": 100,
        "eq_gains": [5, 4, 2, 0, -1, 0, 1, 2, 3, 3],
    },
    "Desktop Speakers Rich": {
        "boost_vol": 125,
        "bass_boost": 60,
        "stereo_width": 115,
        "crossfeed": 0,
        "distance": 15,
        "elevation": 20,
        "center_focus": 25,
        "room_mode": "None",
        "room_intensity": 100,
        "eq_gains": [4, 3, 1, 0, 0, 1, 2, 3, 3, 2],
    },
    "Late Night Cinema": {
        "boost_vol": 155,
        "bass_boost": 90,
        "stereo_width": 150,
        "crossfeed": 15,
        "distance": 25,
        "elevation": 40,
        "center_focus": 55,
        "room_mode": "Cinema",
        "room_intensity": 120,
        "eq_gains": [6, 5, 2, -1, -2, 1, 3, 4, 4, 3],
    },
    "FPS Footsteps": {
        "boost_vol": 145,
        "bass_boost": 10,
        "stereo_width": 160,
        "crossfeed": 0,
        "distance": 0,
        "elevation": 65,
        "center_focus": 30,
        "room_mode": "None",
        "room_intensity": 100,
        "eq_gains": [-3, -2, -2, -1, 0, 2, 4, 6, 6, 4],
    },
}


def acquire_single_instance_mutex():
    """Creates a named Windows Mutex; returns handle if first instance, or None if already running."""
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, True, MUTEX_NAME)
    last_err = kernel32.GetLastError()
    ERROR_ALREADY_EXISTS = 183
    if last_err == ERROR_ALREADY_EXISTS:
        if handle:
            kernel32.CloseHandle(handle)
        return None
    return handle


def bring_existing_instance_to_front():
    """Finds an existing Volume Booster Pro window (even if hidden in tray) and restores it."""
    user32 = ctypes.windll.user32
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value.startswith(WINDOW_FIND_TITLE):
                SW_RESTORE = 9
                SW_SHOW = 5
                user32.ShowWindow(hwnd, SW_SHOW)
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.SetForegroundWindow(hwnd)
                return False
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)


class CircularGauge(ctk.CTkCanvas):
    """Multi-ring visual indicator for Output Level, Bass, and Spatial Width."""

    def __init__(self, master, size=134, **kwargs):
        super().__init__(
            master,
            width=size,
            height=size,
            bg="#1a1a1a",
            highlightthickness=0,
            **kwargs,
        )
        self.size = size
        self.draw_gauge(100, 0, 100, False)

    def draw_gauge(self, percentage, bass_pct=0, width_pct=100, bypassed=False):
        self.delete("all")
        pad = 14
        x0, y0 = pad, pad
        x1, y1 = self.size - pad, self.size - pad

        self.create_oval(x0, y0, x1, y1, outline="#2d2d2d", width=11)

        if bypassed:
            arc_color = "#6b7280"
        elif percentage == 0:
            arc_color = "#ef4444"
        elif percentage <= 100:
            arc_color = "#3b8ed0"
        elif percentage <= 200:
            arc_color = "#f59e0b"
        else:
            arc_color = "#ef4444"

        ratio = max(0.0, min(1.0, percentage / 300.0))
        if ratio > 0:
            self.create_arc(
                x0,
                y0,
                x1,
                y1,
                start=90,
                extent=-359.9 * ratio,
                style=tk.ARC,
                outline=arc_color,
                width=11,
            )

        in_pad = 26
        ix0, iy0 = in_pad, in_pad
        ix1, iy1 = self.size - in_pad, self.size - in_pad
        self.create_oval(ix0, iy0, ix1, iy1, outline="#242424", width=5)

        if bass_pct > 0 and percentage > 0 and not bypassed:
            bass_ratio = max(0.0, min(1.0, bass_pct / 150.0))
            bass_col = "#ec4899" if bass_pct > 100 else "#a855f7"
            self.create_arc(
                ix0,
                iy0,
                ix1,
                iy1,
                start=90,
                extent=-359.9 * bass_ratio,
                style=tk.ARC,
                outline=bass_col,
                width=5,
            )

        if width_pct > 100 and percentage > 0 and not bypassed:
            self.create_oval(
                4, 4, self.size - 4, self.size - 4, outline="#06b6d4", width=2
            )

        cx, cy = self.size / 2, self.size / 2
        if bypassed:
            main_txt = "BYPASS"
            sub_txt = "RAW AUDIO (A/B)"
            sub_col = "#9ca3af"
        elif percentage == 0:
            main_txt = "MUTED"
            sub_txt = "OUTPUT LEVEL"
            sub_col = "#9ca3af"
        else:
            main_txt = f"{int(percentage)}%"
            sub_txt = f"W {int(width_pct)}% | B {int(bass_pct)}%"
            sub_col = "#22d3ee" if width_pct > 100 else "#9ca3af"

        self.create_text(
            cx, cy - 10, text=main_txt, fill="#ffffff", font=("Segoe UI", 17, "bold")
        )
        self.create_text(
            cx, cy + 13, text=sub_txt, fill=sub_col, font=("Segoe UI", 8, "bold")
        )


class VolumeBoosterProApp(ctk.CTk):
    def __init__(self, start_minimized=False):
        super().__init__()
        comtypes.CoInitialize()

        self.title(f"{APP_TITLE} (v{APP_VERSION})")
        self.geometry("480x975")
        self.resizable(False, False)
        self.configure(fg_color="#121212")

        # Apply custom speaker window/taskbar icon after CTk finishes mapping
        self._apply_custom_window_icon()
        self.after(300, self._apply_custom_window_icon)
        self.after(650, self._apply_custom_window_icon)

        # Portable User Data Directory (%APPDATA%\VolumeBoosterPro)
        appdata_root = os.environ.get("APPDATA", os.path.expanduser("~"))
        self.base_dir = os.path.join(appdata_root, "VolumeBoosterPro")
        os.makedirs(self.base_dir, exist_ok=True)

        # Live DSP file directly inside Equalizer APO's native watched config directory
        self.apo_dir = r"C:\Program Files\EqualizerAPO\config"
        self.apo_config_path = os.path.join(self.apo_dir, "apo_live.txt")
        self.presets_file_path = os.path.join(self.base_dir, "user_presets.json")
        self.device_map_path = os.path.join(self.base_dir, "device_defaults.json")
        self.app_profiles_path = os.path.join(self.base_dir, "app_profiles.json")

        self.volume_interface, self.current_device_name, self.audio_status = (
            self._init_audio_endpoint()
        )
        self.presets = self._load_json(self.presets_file_path, DEFAULT_PRESETS)
        self.device_defaults = self._load_json(self.device_map_path, {})

        # Load User-Selectable Per-App Profile Mappings & Ignored Apps
        raw_app_cfg = self._load_json(
            self.app_profiles_path,
            {"bindings": dict(DEFAULT_APP_PROFILES), "ignored": list(DEFAULT_IGNORED_APPS)},
        )
        self.app_bindings = {
            k.lower(): v for k, v in raw_app_cfg.get("bindings", DEFAULT_APP_PROFILES).items()
        }
        self.ignored_apps = set(
            x.lower() for x in raw_app_cfg.get("ignored", DEFAULT_IGNORED_APPS)
        )
        self.current_preset_name = "Default Flat"

        # Core Audio States & Pre-Launch Baseline Snapshot
        self.is_muted = False
        self.initial_mute_state = False
        self.is_bypassed = False
        self.anti_clip_enabled = True
        self.auto_profile_enabled = False
        self.last_detected_app = ""

        self.sys_vol = 50
        self.initial_sys_vol = 50
        self.pre_boost_sys_vol = None
        self.boost_vol = 100
        self.bass_boost = 0

        # Debounce, Cleanup & Reload Counters
        self._dsp_after_id = None
        self._reload_seq = 0
        self._suppress_slider_callbacks = False
        self._cleaned_up_on_exit = False

        # System Tray State
        self.tray_icon = None
        self.is_hidden_to_tray = False

        # Spatial & Environment Parameters
        self.stereo_width = 100
        self.crossfeed = 0
        self.distance = 0
        self.elevation = 0
        self.center_focus = 0
        self.room_mode = "None"
        self.room_intensity = 100

        # 10-Band Parametric EQ
        self.eq_freqs = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
        self.eq_gains = {f: 0.0 for f in self.eq_freqs}
        self.eq_sliders = {}
        self.eq_val_labels = {}

        if self.volume_interface:
            try:
                self.is_muted = bool(self.volume_interface.GetMute())
                self.sys_vol = round(
                    self.volume_interface.GetMasterVolumeLevelScalar() * 100
                )
                self.initial_mute_state = self.is_muted
                self.initial_sys_vol = self.sys_vol
            except Exception as e:
                self.audio_status = f"Read Error: {e}"

        atexit.register(self._restore_baseline_audio_on_exit)

        self._build_ui()
        self._ensure_apo_linked()
        self._load_default_for_device(self.current_device_name)
        self._update_env_slider_state()
        self._apply_apo_dsp()
        self._sync_ui_states()

        if HAS_TRAY:
            self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
            self._start_tray_icon()
            if start_minimized:
                self.after(150, self.hide_to_tray)
        else:
            self.protocol("WM_DELETE_WINDOW", self.quit_application)

        self.after(500, self._poll_system_state)

    def _apply_custom_window_icon(self):
        """Forces custom speaker icon onto both title bar and taskbar, overriding CTk's default."""
        self.update_idletasks()
        ico_path = get_bundled_asset_path("app_icon.ico")
        png_path = get_bundled_asset_path("app_icon.png")

        if os.path.exists(png_path):
            try:
                pil_icon = Image.open(png_path).convert("RGBA").resize((64, 64), Image.LANCZOS)
                self._tk_window_icon = ImageTk.PhotoImage(pil_icon)
                self.iconphoto(True, self._tk_window_icon)
            except Exception:
                pass

        if os.path.exists(ico_path):
            try:
                self.iconbitmap(default=ico_path)
                self.wm_iconbitmap(ico_path)
            except Exception:
                pass

    def _ensure_apo_linked(self):
        """Verifies Equalizer APO is installed and config.txt includes apo_live.txt directly."""
        if not os.path.isdir(self.apo_dir):
            self.status_label.configure(
                text="⚠️ Equalizer APO not detected — click '⚙ APO' or install APO",
                text_color="#f59e0b",
            )
            return

        main_cfg = os.path.join(self.apo_dir, "config.txt")
        needs_link = False

        if not os.path.exists(self.apo_config_path):
            needs_link = True
        else:
            try:
                with open(self.apo_config_path, "a", encoding="ascii"):
                    pass
            except PermissionError:
                needs_link = True

        if needs_link:
            user = os.environ.get("USERNAME", "")
            ps_cmd = (
                f'[System.IO.File]::WriteAllText("{main_cfg}", "Include: apo_live.txt`r`n"); '
                f'[System.IO.File]::WriteAllText("{self.apo_config_path}", "Preamp: 0.0 dB`r`n"); '
                f'icacls "{self.apo_config_path}" /grant "{user}:(F)"'
            )
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", "powershell.exe", f'-NoProfile -Command "{ps_cmd}"', None, 0
            )

    # --- Windows System Tray Integration ---

    def _create_tray_badge_image(self):
        png_path = get_bundled_asset_path("app_icon.png")
        if os.path.exists(png_path):
            try:
                return Image.open(png_path).convert("RGBA").resize((64, 64), Image.LANCZOS)
            except Exception:
                pass

        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.ellipse((2, 2, 62, 62), fill="#121212", outline="#06b6d4", width=4)
        bars = [
            (18, 28, 24, 46, "#3b8ed0"),
            (29, 18, 35, 46, "#f59e0b"),
            (40, 24, 46, 46, "#a855f7"),
        ]
        for x0, y0, x1, y1, color in bars:
            draw.rounded_rectangle((x0, y0, x1, y1), radius=3, fill=color)
        return img

    def _make_preset_tray_action(self, preset_name):
        def action(icon, item):
            self.after(0, lambda: self._tray_select_preset(preset_name))
        return action

    def _make_preset_tray_checked(self, preset_name):
        def checked(item):
            return self.current_preset_name == preset_name
        return checked

    def _build_tray_menu(self):
        preset_items = [
            pystray.MenuItem(
                name,
                self._make_preset_tray_action(name),
                checked=self._make_preset_tray_checked(name),
            )
            for name in list(self.presets.keys())
        ]

        return pystray.Menu(
            pystray.MenuItem(
                f"Show Volume Booster Pro (v{APP_VERSION})",
                lambda icon, item: self.after(0, self.restore_from_tray),
                default=True,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "A/B Bypass (Raw Audio)",
                lambda icon, item: self.after(0, self.toggle_ab_bypass),
                checked=lambda item: self.is_bypassed,
            ),
            pystray.MenuItem(
                "Mute Audio",
                lambda icon, item: self.after(0, self.toggle_mute),
                checked=lambda item: self.is_muted,
            ),
            pystray.MenuItem("Presets", pystray.Menu(*preset_items)),
            pystray.MenuItem(
                "About (Coded by 'E.G.Kane' 2026)",
                lambda icon, item: self.after(0, self._open_about_tab),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Exit Completely",
                lambda icon, item: self.after(0, self.quit_application),
            ),
        )

    def _open_about_tab(self):
        self.restore_from_tray()
        self.tabview.set("About")

    def _start_tray_icon(self):
        if not HAS_TRAY:
            return
        icon_img = self._create_tray_badge_image()
        self.tray_icon = pystray.Icon(
            "VolumeBoosterPro",
            icon_img,
            f"Volume Booster Pro v{APP_VERSION}",
            menu=self._build_tray_menu(),
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _refresh_tray_menu(self):
        if self.tray_icon:
            try:
                self.tray_icon.menu = self._build_tray_menu()
                self.tray_icon.update_menu()
            except Exception:
                pass

    def _tray_select_preset(self, preset_name):
        self.preset_dropdown.set(preset_name)
        self.on_select_preset(preset_name, save_to_device=True)
        self._refresh_tray_menu()

    def hide_to_tray(self):
        if not HAS_TRAY:
            self.quit_application()
            return
        self.withdraw()
        self.is_hidden_to_tray = True
        self._refresh_tray_menu()

    def restore_from_tray(self):
        self.deiconify()
        self.lift()
        self.focus_force()
        self._apply_custom_window_icon()
        self.is_hidden_to_tray = False

    def _restore_baseline_audio_on_exit(self):
        """Resets Equalizer APO to 100% neutral identity and restores pre-launch Windows volume."""
        if self._cleaned_up_on_exit:
            return
        self._cleaned_up_on_exit = True

        if self._dsp_after_id is not None:
            try:
                self.after_cancel(self._dsp_after_id)
            except Exception:
                pass
            self._dsp_after_id = None

        self._write_neutral_bypass_dsp(reason="EXIT CLEANUP — RESTORED ORIGINAL AUDIO")

        if self.volume_interface:
            try:
                self.volume_interface.SetMute(int(self.initial_mute_state), None)
                self.volume_interface.SetMasterVolumeLevelScalar(
                    max(0.0, min(1.0, self.initial_sys_vol / 100.0)), None
                )
            except Exception:
                pass

    def quit_application(self):
        self._restore_baseline_audio_on_exit()
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.destroy()

    # --- Audio Endpoint & Persistence ---

    def _init_audio_endpoint(self):
        try:
            devices = AudioUtilities.GetSpeakers()
            dev_name = getattr(devices, "FriendlyName", "Default Output Device")
            if hasattr(devices, "EndpointVolume"):
                return devices.EndpointVolume, dev_name, "Connected"
            interface = devices.Activate(
                IAudioEndpointVolume._iid_, CLSCTX_ALL, None
            )
            return cast(interface, POINTER(IAudioEndpointVolume)), dev_name, "Connected"
        except Exception as e:
            return None, "Unknown Device", f"Audio Hook Failed: {e}"

    def _load_json(self, path, fallback_dict):
        data = dict(fallback_dict)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data.update(loaded)
            except Exception as e:
                print(f"JSON load error ({path}): {e}")
        return data

    def _save_json(self, path, data):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"JSON save error ({path}): {e}")

    def _save_app_profiles(self):
        self._save_json(
            self.app_profiles_path,
            {
                "bindings": self.app_bindings,
                "ignored": sorted(list(self.ignored_apps)),
            },
        )

    def _capture_current_settings(self):
        return {
            "boost_vol": self.boost_vol,
            "bass_boost": self.bass_boost,
            "stereo_width": self.stereo_width,
            "crossfeed": self.crossfeed,
            "distance": self.distance,
            "elevation": self.elevation,
            "center_focus": self.center_focus,
            "room_mode": self.room_mode,
            "room_intensity": self.room_intensity,
            "eq_gains": [self.eq_gains[f] for f in self.eq_freqs],
        }

    def _save_device_default_state(self):
        if not self.current_device_name or self.current_device_name == "Unknown Device":
            return
        self.device_defaults[self.current_device_name] = {
            "preset_name": self.current_preset_name,
            "settings": self._capture_current_settings(),
        }
        self._save_json(self.device_map_path, self.device_defaults)

    def _load_default_for_device(self, dev_name):
        if dev_name in self.device_defaults:
            entry = self.device_defaults[dev_name]
            preset_label = entry.get("preset_name", "Custom Device Profile")
            settings = entry.get("settings", {})
            if settings:
                self._apply_settings_dict(settings, preset_label)
                self.status_label.configure(
                    text=f"🎧 Auto-loaded profile for: {dev_name[:28]}",
                    text_color="#10b981",
                )
                return

        lower_dev = dev_name.lower()
        if any(k in lower_dev for k in ["bt700", "poly", "headphone", "headset", "earphone", "buds", "airpods"]):
            starter = "Poly BT700 Music"
        elif any(k in lower_dev for k in ["speaker", "realtek", "soundbar"]):
            starter = "Desktop Speakers Rich"
        else:
            starter = "Default Flat"

        if starter in self.presets:
            self.preset_dropdown.set(starter)
            self.on_select_preset(starter, save_to_device=True)

    # --- UI Construction ---

    def _build_ui(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=18, pady=(10, 4))

        ctk.CTkLabel(
            header,
            text="Volume Booster Pro",
            font=("Segoe UI", 18, "bold"),
            text_color="#ffffff",
        ).pack(side="left")

        self.ab_btn = ctk.CTkButton(
            header,
            text="A/B: PROCESSED",
            width=112,
            height=28,
            font=("Segoe UI", 10, "bold"),
            fg_color="#10b981",
            hover_color="#059669",
            command=self.toggle_ab_bypass,
        )
        self.ab_btn.pack(side="right", padx=(3, 0))

        ctk.CTkButton(
            header,
            text="⚙ APO",
            width=64,
            height=28,
            font=("Segoe UI", 10, "bold"),
            fg_color="#262626",
            hover_color="#374151",
            command=self.open_apo_device_selector,
        ).pack(side="right", padx=3)

        if HAS_TRAY:
            ctk.CTkButton(
                header,
                text="🗕 Tray",
                width=62,
                height=28,
                font=("Segoe UI", 10, "bold"),
                fg_color="#262626",
                hover_color="#374151",
                command=self.hide_to_tray,
            ).pack(side="right", padx=3)

        gauge_card = ctk.CTkFrame(self, fg_color="#1a1a1a", corner_radius=14)
        gauge_card.pack(fill="x", padx=18, pady=4)

        self.device_badge = ctk.CTkLabel(
            gauge_card,
            text=f"🔊 Active Output: {self.current_device_name}",
            font=("Segoe UI", 11, "bold"),
            text_color="#22d3ee",
        )
        self.device_badge.pack(pady=(8, 0))

        self.gauge = CircularGauge(gauge_card, size=130)
        self.gauge.pack(pady=(4, 2))

        self.status_label = ctk.CTkLabel(
            gauge_card,
            text="✅ Live DSP Active",
            font=("Segoe UI", 10, "bold"),
            text_color="#10b981",
        )
        self.status_label.pack(pady=(0, 6))

        preset_bar = ctk.CTkFrame(gauge_card, fg_color="#242424", corner_radius=10)
        preset_bar.pack(fill="x", padx=12, pady=(0, 10))

        ctk.CTkLabel(
            preset_bar,
            text="Preset:",
            font=("Segoe UI", 11, "bold"),
            text_color="#9ca3af",
        ).pack(side="left", padx=(10, 6), pady=6)

        self.preset_dropdown = ctk.CTkOptionMenu(
            preset_bar,
            values=list(self.presets.keys()),
            width=200,
            height=28,
            fg_color="#333333",
            button_color="#3b8ed0",
            font=("Segoe UI", 11, "bold"),
            command=self.on_select_preset,
        )
        self.preset_dropdown.set("Default Flat")
        self.preset_dropdown.pack(side="left", padx=4, pady=6)

        ctk.CTkButton(
            preset_bar,
            text="+ Save",
            width=64,
            height=28,
            font=("Segoe UI", 11, "bold"),
            fg_color="#10b981",
            hover_color="#059669",
            command=self.open_save_preset_dialog,
        ).pack(side="left", padx=4, pady=6)

        ctk.CTkButton(
            preset_bar,
            text="🗑",
            width=34,
            height=28,
            font=("Segoe UI", 12),
            fg_color="#dc2626",
            hover_color="#b91c1c",
            command=self.delete_selected_preset,
        ).pack(side="right", padx=(2, 8), pady=6)

        self.tabview = ctk.CTkTabview(
            self,
            fg_color="#1a1a1a",
            segmented_button_fg_color="#262626",
            segmented_button_selected_color="#3b8ed0",
            corner_radius=14,
        )
        self.tabview.pack(fill="both", expand=True, padx=18, pady=4)

        self.tab_main = self.tabview.add("Gain & Spatial 3D")
        self.tab_eq = self.tabview.add("10-Band EQ")
        self.tab_smart = self.tabview.add("Smart & Protection")
        self.tab_about = self.tabview.add("About")

        self._build_main_spatial_tab()
        self._build_eq_tab()
        self._build_smart_tab()
        self._build_about_tab()

        media_card = ctk.CTkFrame(self, fg_color="#1a1a1a", corner_radius=14)
        media_card.pack(fill="x", padx=18, pady=(4, 10))

        info_row = ctk.CTkFrame(media_card, fg_color="transparent")
        info_row.pack(fill="x", padx=14, pady=(8, 6))

        text_col = ctk.CTkFrame(info_row, fg_color="transparent")
        text_col.pack(side="left", fill="x", expand=True)

        self.track_title_label = ctk.CTkLabel(
            text_col,
            text="No active media detected",
            font=("Segoe UI", 12, "bold"),
            text_color="#ffffff",
            anchor="w",
        )
        self.track_title_label.pack(fill="x")

        self.track_artist_label = ctk.CTkLabel(
            text_col,
            text="Play music or video to control playback",
            font=("Segoe UI", 10),
            text_color="#9ca3af",
            anchor="w",
        )
        self.track_artist_label.pack(fill="x")

        btn_col = ctk.CTkFrame(info_row, fg_color="transparent")
        btn_col.pack(side="right")

        ctk.CTkButton(
            btn_col,
            text="⏮",
            width=38,
            height=32,
            fg_color="#262626",
            command=lambda: self._trigger_media_action("prev"),
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_col,
            text="⏯",
            width=46,
            height=32,
            fg_color="#3b8ed0",
            command=lambda: self._trigger_media_action("play_pause"),
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_col,
            text="⏭",
            width=38,
            height=32,
            fg_color="#262626",
            command=lambda: self._trigger_media_action("next"),
        ).pack(side="left", padx=2)

    def _add_slider_row(self, parent, label_text, from_, to_, init_val, color, callback, unit="%"):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(2, 0))

        ctk.CTkLabel(
            row, text=label_text, font=("Segoe UI", 11, "bold"), text_color="#e5e7eb"
        ).pack(side="left")

        val_lbl = ctk.CTkLabel(
            row, text=f"{int(init_val)}{unit}", font=("Segoe UI", 11, "bold"), text_color=color
        )
        val_lbl.pack(side="right")

        slider = ctk.CTkSlider(
            parent,
            from_=from_,
            to=to_,
            number_of_steps=int(to_ - from_),
            height=14,
            progress_color=color,
            button_color="#ffffff",
            command=callback,
        )
        slider.set(init_val)
        slider.pack(fill="x", padx=10, pady=(1, 2))
        return slider, val_lbl

    def _format_bass_label(self, val):
        bass_db = round(14.0 * (val / 100.0), 1)
        if val > 100:
            return f"{val}% (+{bass_db} dB SLAM)"
        return f"{val}% (+{bass_db} dB)"

    def _build_main_spatial_tab(self):
        self.sys_slider, self.sys_vol_label = self._add_slider_row(
            self.tab_main, "System Volume", 0, 100, self.sys_vol, "#3b8ed0", self.on_sys_volume_change
        )
        self.boost_slider, self.boost_vol_label = self._add_slider_row(
            self.tab_main, "Volume Booster", 100, 300, 100, "#f59e0b", self.on_boost_change
        )
        self.bass_slider, self.bass_vol_label = self._add_slider_row(
            self.tab_main, "Sub-Bass & Punch Booster", 0, 150, 0, "#a855f7", self.on_bass_change
        )
        self.bass_vol_label.configure(text=self._format_bass_label(0))

        q_frame = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        q_frame.pack(fill="x", padx=10, pady=3)

        self.mute_btn = ctk.CTkButton(
            q_frame, text="Mute", width=65, height=26, fg_color="#262626", command=self.toggle_mute
        )
        self.mute_btn.pack(side="left", padx=(0, 4))

        for pct in [50, 100, 150, 200]:
            ctk.CTkButton(
                q_frame,
                text=f"{pct}%",
                width=54,
                height=26,
                fg_color="#262626",
                command=lambda p=pct: self.apply_volume_preset(p),
            ).pack(side="left", padx=2)

        ctk.CTkButton(
            q_frame,
            text="MAX",
            width=58,
            height=26,
            fg_color="#dc2626",
            command=lambda: self.apply_volume_preset(300),
        ).pack(side="right")

        ctk.CTkLabel(
            self.tab_main,
            text="SPATIAL AUDIO ENGINE",
            font=("Segoe UI", 10, "bold"),
            text_color="#22d3ee",
        ).pack(pady=(4, 0))

        self.width_slider, self.width_label = self._add_slider_row(
            self.tab_main, "Stereo Width (3D Soundstage)", 0, 200, 100, "#06b6d4", self.on_spatial_param_change
        )
        self.crossfeed_slider, self.crossfeed_label = self._add_slider_row(
            self.tab_main, "Headphone Crossfeed", 0, 100, 0, "#06b6d4", self.on_spatial_param_change
        )
        self.distance_slider, self.distance_label = self._add_slider_row(
            self.tab_main, "Virtual Distance (Air & Depth)", 0, 100, 0, "#06b6d4", self.on_spatial_param_change
        )
        self.elevation_slider, self.elevation_label = self._add_slider_row(
            self.tab_main, "Height / Elevation (HRTF)", 0, 100, 0, "#06b6d4", self.on_spatial_param_change
        )
        self.center_slider, self.center_label = self._add_slider_row(
            self.tab_main, "Center Dialogue Focus", 0, 100, 0, "#06b6d4", self.on_spatial_param_change
        )

        room_card = ctk.CTkFrame(self.tab_main, fg_color="#222222", corner_radius=10)
        room_card.pack(fill="x", padx=8, pady=(5, 2))

        room_row = ctk.CTkFrame(room_card, fg_color="transparent")
        room_row.pack(fill="x", padx=8, pady=(6, 2))

        ctk.CTkLabel(
            room_row,
            text="Acoustic Environment:",
            font=("Segoe UI", 11, "bold"),
            text_color="#e5e7eb",
        ).pack(side="left")

        self.room_dropdown = ctk.CTkOptionMenu(
            room_row,
            values=ACOUSTIC_ENVIRONMENTS,
            width=180,
            height=26,
            fg_color="#0891b2",
            button_color="#0e7490",
            font=("Segoe UI", 11, "bold"),
            command=self.set_room_mode,
        )
        self.room_dropdown.set("None")
        self.room_dropdown.pack(side="right")

        self.env_intensity_slider, self.env_intensity_label = self._add_slider_row(
            room_card,
            "Environment Depth / Intensity",
            0,
            200,
            100,
            "#22d3ee",
            self.on_env_intensity_change,
        )

    def _build_eq_tab(self):
        preset_row = ctk.CTkFrame(self.tab_eq, fg_color="transparent")
        preset_row.pack(fill="x", padx=8, pady=(6, 10))

        eq_presets = {
            "Flat": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            "Bass Boost": [8, 7, 5, 2, 0, 0, 0, 1, 2, 2],
            "Cinema": [6, 5, 2, -1, -2, 0, 2, 3, 4, 3],
            "Gaming": [4, 2, -2, -2, 0, 2, 4, 6, 5, 3],
            "Vocal": [-4, -3, -1, 1, 3, 5, 5, 3, 1, 0],
        }
        for name, curve in eq_presets.items():
            ctk.CTkButton(
                preset_row,
                text=name,
                width=74,
                height=28,
                font=("Segoe UI", 10, "bold"),
                fg_color="#262626",
                hover_color="#3b8ed0",
                command=lambda c=curve: self.apply_eq_curve(c),
            ).pack(side="left", padx=2)

        bands_frame = ctk.CTkFrame(self.tab_eq, fg_color="transparent")
        bands_frame.pack(fill="both", expand=True, padx=4, pady=4)

        for freq in self.eq_freqs:
            col = ctk.CTkFrame(bands_frame, fg_color="transparent")
            col.pack(side="left", fill="y", expand=True)

            val_lbl = ctk.CTkLabel(
                col, text="0dB", font=("Segoe UI", 9, "bold"), text_color="#9ca3af"
            )
            val_lbl.pack()

            slider = ctk.CTkSlider(
                col,
                from_=-12,
                to=12,
                number_of_steps=48,
                orientation="vertical",
                height=225,
                progress_color="#3b8ed0",
                command=lambda v, f=freq: self.on_eq_band_change(f, v),
            )
            slider.set(0)
            slider.pack(pady=4)

            freq_lbl = f"{freq // 1000}k" if freq >= 1000 else str(freq)
            ctk.CTkLabel(
                col, text=freq_lbl, font=("Segoe UI", 9, "bold"), text_color="#e5e7eb"
            ).pack()

            self.eq_sliders[freq] = slider
            self.eq_val_labels[freq] = val_lbl

    def _build_smart_tab(self):
        clip_card = ctk.CTkFrame(self.tab_smart, fg_color="#242424", corner_radius=10)
        clip_card.pack(fill="x", padx=10, pady=(8, 5))

        self.clip_switch = ctk.CTkSwitch(
            clip_card,
            text="Smart Anti-Clipping Headroom Protection",
            font=("Segoe UI", 12, "bold"),
            command=self.on_smart_toggle,
        )
        self.clip_switch.select()
        self.clip_switch.pack(anchor="w", padx=12, pady=(8, 2))

        ctk.CTkLabel(
            clip_card,
            text="Automatically protects clarity when stacking heavy bass + >150% volume boost while preserving low-end thump.",
            font=("Segoe UI", 10),
            text_color="#9ca3af",
            wraplength=380,
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 8))

        app_card = ctk.CTkFrame(self.tab_smart, fg_color="#242424", corner_radius=10)
        app_card.pack(fill="both", expand=True, padx=10, pady=(4, 8))

        self.auto_app_switch = ctk.CTkSwitch(
            app_card,
            text="Per-App Automatic Audio Profiles",
            font=("Segoe UI", 12, "bold"),
            command=self.on_smart_toggle,
        )
        self.auto_app_switch.pack(anchor="w", padx=12, pady=(8, 2))

        self.detected_app_label = ctk.CTkLabel(
            app_card,
            text="Active Audio App: Idle (Enable switch to monitor)",
            font=("Segoe UI", 11, "bold"),
            text_color="#22d3ee",
        )
        self.detected_app_label.pack(anchor="w", padx=12, pady=(0, 6))

        # Selectable App Picker Row
        picker_row = ctk.CTkFrame(app_card, fg_color="transparent")
        picker_row.pack(fill="x", padx=10, pady=2)

        initial_apps = sorted(
            list(set(list(self.app_bindings.keys()) + ["spotify.exe", "chrome.exe", "msedge.exe", "vlc.exe"]))
        )
        self.app_selector_dropdown = ctk.CTkOptionMenu(
            picker_row,
            values=initial_apps,
            width=185,
            height=26,
            fg_color="#333333",
            button_color="#3b8ed0",
            font=("Segoe UI", 10, "bold"),
        )
        self.app_selector_dropdown.set(initial_apps[0])
        self.app_selector_dropdown.pack(side="left", padx=(2, 4))

        ctk.CTkButton(
            picker_row,
            text="↻",
            width=30,
            height=26,
            font=("Segoe UI", 11, "bold"),
            fg_color="#262626",
            hover_color="#374151",
            command=self._refresh_selectable_apps,
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            picker_row,
            text="🚫 Ignore App",
            width=92,
            height=26,
            font=("Segoe UI", 10, "bold"),
            fg_color="#4b5563",
            hover_color="#374151",
            command=self._ignore_selected_app,
        ).pack(side="right", padx=(2, 2))

        # Target Preset Assignment Row
        bind_row = ctk.CTkFrame(app_card, fg_color="transparent")
        bind_row.pack(fill="x", padx=10, pady=(4, 4))

        self.app_target_preset_dropdown = ctk.CTkOptionMenu(
            bind_row,
            values=list(self.presets.keys()),
            width=215,
            height=26,
            fg_color="#333333",
            button_color="#10b981",
            font=("Segoe UI", 10, "bold"),
        )
        self.app_target_preset_dropdown.set("Poly BT700 Music")
        self.app_target_preset_dropdown.pack(side="left", padx=(2, 4))

        ctk.CTkButton(
            bind_row,
            text="+ Bind App",
            width=88,
            height=26,
            font=("Segoe UI", 10, "bold"),
            fg_color="#10b981",
            hover_color="#059669",
            command=self._bind_selected_app_profile,
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            bind_row,
            text="🗑",
            width=32,
            height=26,
            font=("Segoe UI", 11),
            fg_color="#dc2626",
            hover_color="#b91c1c",
            command=self._remove_selected_app_binding,
        ).pack(side="right", padx=(2, 2))

        self.app_rules_summary = ctk.CTkLabel(
            app_card,
            text="",
            font=("Segoe UI", 9),
            text_color="#9ca3af",
            wraplength=390,
            justify="left",
        )
        self.app_rules_summary.pack(anchor="w", padx=12, pady=(4, 8))
        self._update_app_rules_summary()

    def _update_app_rules_summary(self):
        if not hasattr(self, "app_rules_summary"):
            return
        if self.app_bindings:
            pairs = [f"{app} → {preset}" for app, preset in sorted(self.app_bindings.items())]
            rules_str = "Active App Rules: " + "  |  ".join(pairs)
        else:
            rules_str = "Active App Rules: None (apps keep current device preset)"
        self.app_rules_summary.configure(text=rules_str)

    def _get_live_audio_sessions(self, include_silent=False):
        """Returns list of process names holding WASAPI sessions; filters silent apps by default."""
        found = []
        try:
            sessions = AudioUtilities.GetAllSessions()
            for s in sessions:
                if not s.Process:
                    continue
                proc_name = s.Process.name().lower()
                if proc_name in self.ignored_apps:
                    continue

                is_emitting_sound = False
                try:
                    meter = s._ctl.QueryInterface(IAudioMeterInformation)
                    peak = meter.GetPeakValue()
                    if peak > 0.0001:
                        is_emitting_sound = True
                except Exception:
                    is_emitting_sound = (s.State == 1)

                if include_silent or is_emitting_sound:
                    if proc_name not in found:
                        found.append(proc_name)
        except Exception:
            pass
        return found

    def _refresh_selectable_apps(self):
        live_all = self._get_live_audio_sessions(include_silent=True)
        merged = sorted(
            list(set(live_all + list(self.app_bindings.keys()) + ["spotify.exe", "chrome.exe", "msedge.exe", "vlc.exe"]))
        )
        if merged:
            self.app_selector_dropdown.configure(values=merged)
            if live_all:
                self.app_selector_dropdown.set(live_all[0])

    def _bind_selected_app_profile(self):
        app_name = self.app_selector_dropdown.get().strip().lower()
        target_preset = self.app_target_preset_dropdown.get().strip()
        if not app_name or not target_preset:
            return
        self.ignored_apps.discard(app_name)
        self.app_bindings[app_name] = target_preset
        self._save_app_profiles()
        self._update_app_rules_summary()
        self.last_detected_app = ""
        self.status_label.configure(
            text=f"🔗 Bound '{app_name}' → '{target_preset}'", text_color="#22d3ee"
        )

    def _remove_selected_app_binding(self):
        app_name = self.app_selector_dropdown.get().strip().lower()
        if app_name in self.app_bindings:
            del self.app_bindings[app_name]
            self._save_app_profiles()
            self._update_app_rules_summary()
            self.status_label.configure(
                text=f"🗑 Removed rule for '{app_name}'", text_color="#9ca3af"
            )

    def _ignore_selected_app(self):
        app_name = self.app_selector_dropdown.get().strip().lower()
        if not app_name:
            return
        self.app_bindings.pop(app_name, None)
        self.ignored_apps.add(app_name)
        self._save_app_profiles()
        self._update_app_rules_summary()
        self._refresh_selectable_apps()
        self.status_label.configure(
            text=f"🚫 Ignored non-audio app: '{app_name}'", text_color="#f59e0b"
        )

    def _build_about_tab(self):
        hero_card = ctk.CTkFrame(self.tab_about, fg_color="#242424", corner_radius=12)
        hero_card.pack(fill="x", padx=12, pady=(10, 6))

        png_path = get_bundled_asset_path("app_icon.png")
        if os.path.exists(png_path):
            try:
                pil_logo = Image.open(png_path).convert("RGBA")
                self.about_logo_img = ctk.CTkImage(
                    light_image=pil_logo, dark_image=pil_logo, size=(76, 76)
                )
                ctk.CTkLabel(hero_card, image=self.about_logo_img, text="").pack(
                    pady=(12, 2)
                )
            except Exception:
                pass

        ctk.CTkLabel(
            hero_card,
            text="Volume Booster Pro",
            font=("Segoe UI", 19, "bold"),
            text_color="#ffffff",
        ).pack(pady=(4, 1))

        ctk.CTkLabel(
            hero_card,
            text=f"Version {APP_VERSION}  •  Spatial & Studio DSP Engine",
            font=("Segoe UI", 11, "bold"),
            text_color="#22d3ee",
        ).pack(pady=(0, 8))

        author_badge = ctk.CTkFrame(hero_card, fg_color="#1a1a1a", corner_radius=8)
        author_badge.pack(padx=20, pady=(2, 12), fill="x")

        ctk.CTkLabel(
            author_badge,
            text="Coded by 'E.G.Kane' 2026",
            font=("Segoe UI", 14, "bold"),
            text_color="#10b981",
        ).pack(pady=8)

        details_card = ctk.CTkFrame(self.tab_about, fg_color="#242424", corner_radius=12)
        details_card.pack(fill="both", expand=True, padx=12, pady=(4, 10))

        ctk.CTkLabel(
            details_card,
            text="SYSTEM & DSP ARCHITECTURE",
            font=("Segoe UI", 10, "bold"),
            text_color="#9ca3af",
        ).pack(anchor="w", padx=14, pady=(10, 4))

        specs_text = (
            "• Gain & Low-End: Up to 300% tandem output boost + multi-stage sub-bass slam with smart anti-clipping headroom protection.\n"
            "• Spatial Audio Engine: Stereo width expansion, headphone crossfeed, HRTF elevation, center dialogue focus, and 9 scalable acoustic environments.\n"
            "• Precision EQ & Profiles: 10-band parametric EQ, true-identity A/B bypass, selectable per-app rules, and clean exit audio restoration."
        )
        ctk.CTkLabel(
            details_card,
            text=specs_text,
            font=("Segoe UI", 10),
            text_color="#e5e7eb",
            wraplength=380,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 10))

    def open_apo_device_selector(self):
        candidates = [
            r"C:\Program Files\EqualizerAPO\DeviceSelector.exe",
            r"C:\Program Files\EqualizerAPO\Configurator.exe",
            r"C:\Program Files (x86)\EqualizerAPO\DeviceSelector.exe",
            r"C:\Program Files (x86)\EqualizerAPO\Configurator.exe",
        ]
        target_exe = next((p for p in candidates if os.path.exists(p)), None)

        if target_exe:
            try:
                ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", target_exe, None, os.path.dirname(target_exe), 1
                )
            except Exception as e:
                self.status_label.configure(
                    text=f"⚠️ Could not launch APO Setup: {e}",
                    text_color="#f59e0b",
                )
        else:
            install_now = messagebox.askyesno(
                "Equalizer APO Not Found",
                "Equalizer APO is not installed on this PC.\n\nInstall it automatically via winget now?",
            )
            if install_now:
                subprocess.Popen(
                    [
                        "cmd",
                        "/c",
                        "winget install --id JonasThedering.EqualizerAPO -e --accept-package-agreements --accept-source-agreements && pause",
                    ],
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )

    # --- Custom Preset & Per-Device Save / Load / Delete ---

    def open_save_preset_dialog(self):
        dialog = ctk.CTkInputDialog(
            text=f"Save preset (will also set as default for {self.current_device_name[:25]}):",
            title="Save Custom Preset",
        )
        name = dialog.get_input()
        if not name or not name.strip():
            return

        clean_name = name.strip()
        self.presets[clean_name] = self._capture_current_settings()
        self._save_json(self.presets_file_path, self.presets)
        keys = list(self.presets.keys())
        self.preset_dropdown.configure(values=keys)
        self.preset_dropdown.set(clean_name)
        if hasattr(self, "app_target_preset_dropdown"):
            self.app_target_preset_dropdown.configure(values=keys)
        self.current_preset_name = clean_name
        self._save_device_default_state()
        self._refresh_tray_menu()
        self.status_label.configure(
            text=f"💾 Saved '{clean_name}' as default for this device",
            text_color="#22d3ee",
        )

    def _apply_settings_dict(self, data, label_name):
        self.current_preset_name = label_name
        if label_name in self.presets:
            self.preset_dropdown.set(label_name)

        target_boost = int(data.get("boost_vol", 100))
        target_sys = 100 if target_boost > 100 else self.sys_vol
        self._set_volume_tandem(
            sys_pct=target_sys,
            boost_pct=target_boost,
            write_windows_vol=(target_boost > 100 and self.sys_vol < 100),
            trigger_dsp=False,
        )

        self.bass_boost = int(data.get("bass_boost", 0))
        self.bass_slider.set(self.bass_boost)
        self.bass_slider.configure(
            progress_color="#ec4899" if self.bass_boost > 100 else "#a855f7"
        )
        self.bass_vol_label.configure(
            text=self._format_bass_label(self.bass_boost),
            text_color="#f472b6" if self.bass_boost > 100 else "#a855f7",
        )

        self.stereo_width = int(data.get("stereo_width", 100))
        self.crossfeed = int(data.get("crossfeed", 0))
        self.distance = int(data.get("distance", 0))
        self.elevation = int(data.get("elevation", 0))
        self.center_focus = int(data.get("center_focus", 0))

        self.width_slider.set(self.stereo_width)
        self.crossfeed_slider.set(self.crossfeed)
        self.distance_slider.set(self.distance)
        self.elevation_slider.set(self.elevation)
        self.center_slider.set(self.center_focus)

        self.width_label.configure(text=f"{self.stereo_width}%")
        self.crossfeed_label.configure(text=f"{self.crossfeed}%")
        self.distance_label.configure(text=f"{self.distance}%")
        self.elevation_label.configure(text=f"{self.elevation}%")
        self.center_label.configure(text=f"{self.center_focus}%")

        room = data.get("room_mode", "None")
        if room not in ACOUSTIC_ENVIRONMENTS:
            room = "None"
        self.room_mode = room
        self.room_dropdown.set(room)

        self.room_intensity = int(data.get("room_intensity", 100))
        self.env_intensity_slider.set(self.room_intensity)
        self.env_intensity_label.configure(text=f"{self.room_intensity}%")
        self._update_env_slider_state()

        curve = data.get("eq_gains", [0] * 10)
        for freq, gain in zip(self.eq_freqs, curve):
            self.eq_gains[freq] = float(gain)
            self.eq_sliders[freq].set(gain)
            self.eq_val_labels[freq].configure(
                text=f"{gain:+.0f}dB" if gain != 0 else "0dB"
            )

    def on_select_preset(self, preset_name, save_to_device=True):
        data = self.presets.get(preset_name)
        if not data:
            return
        self._apply_settings_dict(data, preset_name)
        if save_to_device:
            self._save_device_default_state()
        self._refresh_tray_menu()
        self._apply_apo_dsp()
        self._sync_ui_states()
        self.status_label.configure(
            text=f"✅ Loaded '{preset_name}' for {self.current_device_name[:24]}",
            text_color="#10b981",
        )

    def delete_selected_preset(self):
        selected = self.preset_dropdown.get()
        if selected in DEFAULT_PRESETS:
            self.status_label.configure(
                text="⚠️ Built-in starter presets cannot be deleted",
                text_color="#f59e0b",
            )
            return

        if selected in self.presets:
            del self.presets[selected]
            self._save_json(self.presets_file_path, self.presets)
            keys = list(self.presets.keys())
            self.preset_dropdown.configure(values=keys)
            self.preset_dropdown.set(keys[0])
            if hasattr(self, "app_target_preset_dropdown"):
                self.app_target_preset_dropdown.configure(values=keys)
            self.on_select_preset(keys[0])
            self._refresh_tray_menu()
            self.status_label.configure(
                text=f"🗑 Deleted preset: '{selected}'", text_color="#9ca3af"
            )

    # --- Unified Tandem Volume & Booster Controller ---

    def _set_volume_tandem(
        self,
        sys_pct,
        boost_pct,
        write_windows_vol=True,
        update_sliders=True,
        trigger_dsp=True,
        immediate_dsp=False,
    ):
        sys_pct = max(0, min(100, int(round(sys_pct))))
        boost_pct = max(100, min(300, int(round(boost_pct))))

        sys_changed = sys_pct != self.sys_vol
        boost_changed = boost_pct != self.boost_vol

        self.sys_vol = sys_pct
        self.boost_vol = boost_pct

        self._suppress_slider_callbacks = True
        try:
            if update_sliders:
                self.sys_slider.set(sys_pct)
                self.boost_slider.set(boost_pct)
            self.sys_vol_label.configure(text=f"{sys_pct}%")
            self.boost_vol_label.configure(text=f"{boost_pct}%")
        finally:
            self._suppress_slider_callbacks = False

        if write_windows_vol and sys_changed and self.volume_interface:
            try:
                if self.is_muted and sys_pct > 0:
                    self.is_muted = False
                    self.volume_interface.SetMute(0, None)
                self.volume_interface.SetMasterVolumeLevelScalar(sys_pct / 100.0, None)
            except Exception:
                pass

        if trigger_dsp and boost_changed:
            if immediate_dsp:
                self._save_device_default_state()
                self._apply_apo_dsp()
            else:
                self._schedule_apo_dsp()

        self._sync_ui_states()

    def toggle_ab_bypass(self):
        self.is_bypassed = not self.is_bypassed
        if self.is_bypassed:
            self.ab_btn.configure(text="A/B: RAW BYPASS", fg_color="#6b7280")
        else:
            self.ab_btn.configure(text="A/B: PROCESSED", fg_color="#10b981")
        self._refresh_tray_menu()
        self._apply_apo_dsp()
        self._sync_ui_states()

    def on_sys_volume_change(self, value):
        if self._suppress_slider_callbacks:
            return
        val = int(round(value))
        self.pre_boost_sys_vol = None
        new_boost = 100 if val < 100 else self.boost_vol
        self._set_volume_tandem(
            sys_pct=val,
            boost_pct=new_boost,
            write_windows_vol=True,
            update_sliders=(new_boost != self.boost_vol),
            trigger_dsp=True,
            immediate_dsp=False,
        )

    def on_boost_change(self, value):
        if self._suppress_slider_callbacks:
            return
        val = int(round(value))

        if val > 100:
            if self.sys_vol < 100 and self.pre_boost_sys_vol is None:
                self.pre_boost_sys_vol = self.sys_vol
            target_sys = 100
        elif val == 100 and self.pre_boost_sys_vol is not None:
            target_sys = self.pre_boost_sys_vol
            self.pre_boost_sys_vol = None
        else:
            target_sys = self.sys_vol

        self._set_volume_tandem(
            sys_pct=target_sys,
            boost_pct=val,
            write_windows_vol=(target_sys != self.sys_vol),
            update_sliders=(target_sys != self.sys_vol),
            trigger_dsp=True,
            immediate_dsp=False,
        )

    def apply_volume_preset(self, total_percent):
        if self.is_muted:
            self.is_muted = False
            if self.volume_interface:
                try:
                    self.volume_interface.SetMute(0, None)
                except Exception:
                    pass

        if total_percent <= 100:
            self.pre_boost_sys_vol = None
            self._set_volume_tandem(
                sys_pct=total_percent,
                boost_pct=100,
                write_windows_vol=True,
                update_sliders=True,
                trigger_dsp=True,
                immediate_dsp=True,
            )
        else:
            if self.sys_vol < 100 and self.pre_boost_sys_vol is None:
                self.pre_boost_sys_vol = self.sys_vol
            self._set_volume_tandem(
                sys_pct=100,
                boost_pct=total_percent,
                write_windows_vol=True,
                update_sliders=True,
                trigger_dsp=True,
                immediate_dsp=True,
            )

    def toggle_mute(self):
        self.is_muted = not self.is_muted
        if self.volume_interface:
            try:
                self.volume_interface.SetMute(int(self.is_muted), None)
            except Exception:
                pass
        self._refresh_tray_menu()
        self._sync_ui_states()

    def on_bass_change(self, value):
        val = int(round(value))
        self.bass_boost = val
        self.bass_slider.configure(
            progress_color="#ec4899" if val > 100 else "#a855f7"
        )
        self.bass_vol_label.configure(
            text=self._format_bass_label(val),
            text_color="#f472b6" if val > 100 else "#a855f7",
        )
        self._schedule_apo_dsp()
        self._sync_ui_states()

    def on_spatial_param_change(self, _=None):
        self.stereo_width = int(round(self.width_slider.get()))
        self.crossfeed = int(round(self.crossfeed_slider.get()))
        self.distance = int(round(self.distance_slider.get()))
        self.elevation = int(round(self.elevation_slider.get()))
        self.center_focus = int(round(self.center_slider.get()))

        self.width_label.configure(text=f"{self.stereo_width}%")
        self.crossfeed_label.configure(text=f"{self.crossfeed}%")
        self.distance_label.configure(text=f"{self.distance}%")
        self.elevation_label.configure(text=f"{self.elevation}%")
        self.center_label.configure(text=f"{self.center_focus}%")

        self._schedule_apo_dsp()
        self._sync_ui_states()

    def _update_env_slider_state(self):
        if self.room_mode == "None":
            self.env_intensity_slider.configure(state="disabled", progress_color="#4b5563")
            self.env_intensity_label.configure(text="Off", text_color="#6b7280")
        else:
            self.env_intensity_slider.configure(state="normal", progress_color="#22d3ee")
            self.env_intensity_label.configure(
                text=f"{self.room_intensity}%", text_color="#22d3ee"
            )

    def set_room_mode(self, mode):
        self.room_mode = mode
        self.room_dropdown.set(mode)
        self._update_env_slider_state()
        self._save_device_default_state()
        self._apply_apo_dsp()

    def on_env_intensity_change(self, value):
        val = int(round(value))
        self.room_intensity = val
        self.env_intensity_label.configure(text=f"{val}%")
        self._schedule_apo_dsp()

    def on_eq_band_change(self, freq, value):
        val = round(float(value), 1)
        self.eq_gains[freq] = val
        self.eq_val_labels[freq].configure(text=f"{val:+.0f}dB" if val != 0 else "0dB")
        self._schedule_apo_dsp()

    def apply_eq_curve(self, curve):
        for freq, gain in zip(self.eq_freqs, curve):
            self.eq_gains[freq] = float(gain)
            self.eq_sliders[freq].set(gain)
            self.eq_val_labels[freq].configure(
                text=f"{gain:+.0f}dB" if gain != 0 else "0dB"
            )
        self._save_device_default_state()
        self._apply_apo_dsp()

    def on_smart_toggle(self):
        self.anti_clip_enabled = bool(self.clip_switch.get())
        self.auto_profile_enabled = bool(self.auto_app_switch.get())
        if self.auto_profile_enabled:
            self.last_detected_app = ""
            self._refresh_selectable_apps()
        else:
            self.detected_app_label.configure(text="Active Audio App: Off")
        self._apply_apo_dsp()

    def _schedule_apo_dsp(self):
        if self._dsp_after_id is not None:
            try:
                self.after_cancel(self._dsp_after_id)
            except Exception:
                pass
        self._dsp_after_id = self.after(50, self._commit_debounced_dsp)

    def _commit_debounced_dsp(self):
        self._dsp_after_id = None
        self._save_device_default_state()
        self._apply_apo_dsp()

    def _trigger_apo_reload(self):
        """Bumps apo_live.txt timestamp inside Equalizer APO's native watched folder."""
        if not os.path.exists(self.apo_config_path):
            return
        try:
            self._reload_seq += 1
            future_ts = time.time() + (self._reload_seq % 10) * 0.1
            os.utime(self.apo_config_path, (future_ts, future_ts))
        except Exception as e:
            print(f"Trigger error: {e}")

    def _write_neutral_bypass_dsp(self, reason="A/B Comparison: RAW BYPASS"):
        """Writes an explicit identity passthrough config so Equalizer APO clears all DSP."""
        if not os.path.isdir(self.apo_dir):
            return
        try:
            bypass_lines = [
                f"# {reason} (seq {self._reload_seq + 1})",
                "Channel: all",
                "Preamp: 0.0 dB",
                "Copy: L=1.0*L+0.0*R R=1.0*R+0.0*L",
                "Delay: 0.0 ms",
                "Filter: ON PK Fc 1000 Hz Gain 0.0 dB Q 1.00",
            ]
            with open(self.apo_config_path, "w", encoding="ascii") as f:
                f.write("\n".join(bypass_lines) + "\n")
            self._trigger_apo_reload()
        except Exception as e:
            print(f"Neutral DSP reset error: {e}")

    def _apply_apo_dsp(self):
        if not os.path.isdir(self.apo_dir):
            return
        try:
            if self.is_bypassed:
                self._write_neutral_bypass_dsp("A/B Comparison: RAW BYPASS")
                if hasattr(self, "status_label"):
                    self.status_label.configure(
                        text="⏸ A/B Bypass Active — Listening to Raw Audio",
                        text_color="#9ca3af",
                    )
                return
            else:
                if hasattr(self, "status_label") and os.path.isdir(self.apo_dir):
                    self.status_label.configure(
                        text=f"✅ Live DSP Active ({self.current_preset_name})",
                        text_color="#10b981",
                    )

            boost_ratio = max(0.0, (self.boost_vol - 100) / 200.0)
            raw_boost_db = 26.0 * (boost_ratio ** 0.85)
            bass_ratio = self.bass_boost / 100.0
            bass_db = 14.0 * bass_ratio

            headroom_trim = 0.0
            if self.anti_clip_enabled and self.bass_boost > 90 and self.boost_vol > 180:
                headroom_trim = min(2.5, ((self.bass_boost - 90) / 60.0) * 1.5)

            final_preamp = round(raw_boost_db - headroom_trim, 2)

            lines = [
                f"# Auto-generated by Python Volume Booster Pro (seq {self._reload_seq + 1})",
                "Channel: all",
                f"Preamp: {final_preamp} dB",
                "Delay: 0.0 ms",
            ]

            if self.boost_vol > 120:
                loudness_lift = round(4.5 * boost_ratio, 2)
                lines.append(f"Filter: ON PK Fc 1200 Hz Gain {loudness_lift} dB Q 0.60")
                lines.append(f"Filter: ON PK Fc 3500 Hz Gain {round(loudness_lift * 0.8, 2)} dB Q 0.70")

            w = self.stereo_width / 100.0
            cf = (self.crossfeed / 100.0) * 0.35
            center_boost = (self.center_focus / 100.0) * 0.25

            mid_gain = 0.5 + center_boost
            side_gain = 0.5 * w
            same_ch = round(mid_gain + side_gain - cf, 3)
            opp_ch = round(mid_gain - side_gain + cf, 3)

            if self.stereo_width != 100 or self.crossfeed > 0 or self.center_focus > 0:
                lines.append(f"Copy: L={same_ch}*L+{opp_ch}*R R={same_ch}*R+{opp_ch}*L")
            else:
                lines.append("Copy: L=1.0*L+0.0*R R=1.0*R+0.0*L")

            if self.center_focus > 0:
                c_db = round(4.5 * (self.center_focus / 100.0), 2)
                lines.append(f"Filter: ON PK Fc 2200 Hz Gain {c_db} dB Q 1.10")

            if self.elevation > 0:
                el_db = round(6.0 * (self.elevation / 100.0), 2)
                lines.append(f"Filter: ON PK Fc 1600 Hz Gain {-round(el_db * 0.4, 2)} dB Q 1.20")
                lines.append(f"Filter: ON PK Fc 7800 Hz Gain {el_db} dB Q 0.90")

            if self.distance > 0:
                dist_cut = round(-7.5 * (self.distance / 100.0), 2)
                lines.append(f"Filter: ON HSC Fc 4500 Hz Gain {dist_cut} dB Q 0.65")

            env_scale = self.room_intensity / 100.0

            if self.room_mode != "None" and env_scale > 0:
                if self.room_mode == "Car Cabin":
                    wet = round(min(0.45, 0.22 * env_scale), 3)
                    dry = round(1.0 - (wet * 0.4), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(2.2 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 95 Hz Gain {round(4.5 * env_scale, 2)} dB Q 0.90")
                    lines.append(f"Filter: ON HSC Fc 8500 Hz Gain {round(-2.5 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Studio":
                    wet = round(min(0.45, 0.24 * env_scale), 3)
                    dry = round(1.0 - (wet * 0.4), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(0.65 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 350 Hz Gain {round(1.5 * env_scale, 2)} dB Q 1.00")
                    lines.append(f"Filter: ON HSC Fc 10000 Hz Gain {round(2.0 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Bathroom (Tile)":
                    wet = round(min(0.85, 0.55 * env_scale), 3)
                    dry = round(max(0.55, 0.75 - (0.10 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(9.5 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(14.5 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 340 Hz Gain {round(5.5 * env_scale, 2)} dB Q 2.50")
                    lines.append(f"Filter: ON PK Fc 1150 Hz Gain {round(5.0 * env_scale, 2)} dB Q 2.80")
                    lines.append(f"Filter: ON PK Fc 2900 Hz Gain {round(6.5 * env_scale, 2)} dB Q 2.20")
                    lines.append(f"Filter: ON PK Fc 5800 Hz Gain {round(5.5 * env_scale, 2)} dB Q 1.80")

                elif self.room_mode == "Hallway (Corridor)":
                    wet = round(min(0.88, 0.60 * env_scale), 3)
                    dry = round(max(0.50, 0.65 - (0.08 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(32.0 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(48.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append("Filter: ON HP Fc 140 Hz Q 0.707")
                    lines.append(f"Filter: ON PK Fc 950 Hz Gain {round(5.5 * env_scale, 2)} dB Q 2.40")
                    lines.append(f"Filter: ON PK Fc 2100 Hz Gain {round(5.0 * env_scale, 2)} dB Q 2.20")
                    lines.append(f"Filter: ON HSC Fc 6500 Hz Gain {round(-3.5 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Cinema":
                    side_neg = round(-0.42 * env_scale, 3)
                    main_pos = round(1.0 + (0.12 * env_scale), 3)
                    lines.append(f"Copy: L={main_pos}*L+{side_neg}*R R={main_pos}*R+{side_neg}*L")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(8.5 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 160 Hz Gain {round(3.5 * env_scale, 2)} dB Q 0.90")
                    lines.append(f"Filter: ON PK Fc 2400 Hz Gain {round(2.5 * env_scale, 2)} dB Q 1.10")
                    lines.append(f"Filter: ON HSC Fc 7500 Hz Gain {round(3.5 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Concert Hall":
                    wet = round(min(0.80, 0.45 * env_scale), 3)
                    dry = round(max(0.65, 0.82 - (0.08 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(22.0 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(34.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 380 Hz Gain {round(4.0 * env_scale, 2)} dB Q 0.85")
                    lines.append(f"Filter: ON HSC Fc 8000 Hz Gain {round(-2.5 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Arena / Stadium":
                    wet = round(min(0.85, 0.55 * env_scale), 3)
                    dry = round(max(0.55, 0.72 - (0.08 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(62.0 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(85.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 70 Hz Gain {round(5.5 * env_scale, 2)} dB Q 0.90")
                    lines.append(f"Filter: ON PK Fc 2800 Hz Gain {round(4.5 * env_scale, 2)} dB Q 1.30")
                    lines.append(f"Filter: ON HSC Fc 7000 Hz Gain {round(-4.5 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Cathedral":
                    wet = round(min(0.88, 0.58 * env_scale), 3)
                    dry = round(max(0.52, 0.70 - (0.08 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(55.0 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(90.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 210 Hz Gain {round(5.0 * env_scale, 2)} dB Q 0.80")
                    lines.append(f"Filter: ON PK Fc 850 Hz Gain {round(3.0 * env_scale, 2)} dB Q 1.20")
                    lines.append(f"Filter: ON HSC Fc 4800 Hz Gain {round(-6.5 * env_scale, 2)} dB Q 0.65")

                elif self.room_mode == "Underwater":
                    cutoff_hz = max(220, int(1400 - (1000 * min(1.18, env_scale))))
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(18.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON LP Fc {cutoff_hz} Hz Q 0.707")
                    lines.append(f"Filter: ON LP Fc {cutoff_hz} Hz Q 0.707")
                    if env_scale >= 0.8:
                        lines.append(f"Filter: ON LP Fc {cutoff_hz} Hz Q 0.707")

            if bass_db > 0:
                sub_thump = round(5.5 * bass_ratio, 2)
                kick_punch = round(3.5 * bass_ratio, 2)
                lines.append(f"Filter: ON LSC Fc 90 Hz Gain {round(bass_db, 2)} dB Q 0.70")
                lines.append(f"Filter: ON PK Fc 55 Hz Gain {sub_thump} dB Q 1.10")
                lines.append(f"Filter: ON PK Fc 115 Hz Gain {kick_punch} dB Q 1.00")

            for freq, gain in self.eq_gains.items():
                if gain != 0.0:
                    lines.append(f"Filter: ON PK Fc {freq} Hz Gain {gain} dB Q 1.41")

            with open(self.apo_config_path, "w", encoding="ascii") as f:
                f.write("\n".join(lines) + "\n")

            self._trigger_apo_reload()
        except Exception as e:
            print(f"APO DSP write error: {e}")

    def _sync_ui_states(self):
        if self.is_muted:
            self.mute_btn.configure(text="Unmute", fg_color="#dc2626")
            self.gauge.draw_gauge(0, 0, 100, self.is_bypassed)
        else:
            self.mute_btn.configure(text="Mute", fg_color="#262626")
            effective = self.sys_vol if self.sys_vol < 100 else self.boost_vol
            self.gauge.draw_gauge(
                effective, self.bass_boost, self.stereo_width, self.is_bypassed
            )

    def _check_per_app_profile(self):
        if not self.auto_profile_enabled:
            return
        try:
            active_names = self._get_live_audio_sessions(include_silent=False)

            if not active_names:
                self.detected_app_label.configure(text="Active Audio App: Idle (No live audio)")
                return

            bound_match = next((a for a in active_names if a in self.app_bindings), None)
            app_name = bound_match if bound_match else active_names[0]
            self.detected_app_label.configure(text=f"Active Audio App: {app_name}")

            if app_name != self.last_detected_app:
                self.last_detected_app = app_name
                target_preset = self.app_bindings.get(app_name)
                if target_preset and target_preset in self.presets:
                    self.preset_dropdown.set(target_preset)
                    self.on_select_preset(target_preset, save_to_device=False)
        except Exception:
            pass

    def _trigger_media_action(self, action):
        if not HAS_WINRT:
            return

        def worker():
            asyncio.run(self._async_media_action(action))

        threading.Thread(target=worker, daemon=True).start()

    async def _async_media_action(self, action):
        try:
            manager = await MediaManager.request_async()
            session = manager.get_current_session()
            if session:
                if action == "play_pause":
                    await session.try_toggle_play_pause_async()
                elif action == "next":
                    await session.try_skip_next_async()
                elif action == "prev":
                    await session.try_skip_previous_async()
        except Exception:
            pass

    async def _fetch_now_playing(self):
        if not HAS_WINRT:
            return None, None
        try:
            manager = await MediaManager.request_async()
            session = manager.get_current_session()
            if session:
                props = await session.try_get_media_properties_async()
                return props.title, props.artist
        except Exception:
            pass
        return None, None

    def _poll_system_state(self):
        new_iface, new_dev_name, _ = self._init_audio_endpoint()
        if new_iface:
            self.volume_interface = new_iface
            if new_dev_name != self.current_device_name:
                self.current_device_name = new_dev_name
                self.device_badge.configure(text=f"🔊 Active Output: {new_dev_name}")
                self._load_default_for_device(new_dev_name)
                self._apply_apo_dsp()
                self._sync_ui_states()

        if self.volume_interface:
            try:
                ext_mute = bool(self.volume_interface.GetMute())
                ext_vol = round(
                    self.volume_interface.GetMasterVolumeLevelScalar() * 100
                )
                if ext_mute != self.is_muted or abs(ext_vol - self.sys_vol) >= 2:
                    self.is_muted = ext_mute
                    new_boost = 100 if ext_vol < 100 else self.boost_vol
                    self._set_volume_tandem(
                        sys_pct=ext_vol,
                        boost_pct=new_boost,
                        write_windows_vol=False,
                        update_sliders=True,
                        trigger_dsp=(new_boost != self.boost_vol),
                        immediate_dsp=True,
                    )
            except Exception:
                pass

        self._check_per_app_profile()

        if HAS_WINRT:
            def update_media():
                title, artist = asyncio.run(self._fetch_now_playing())
                self.after(0, lambda: self._update_media_labels(title, artist))

            threading.Thread(target=update_media, daemon=True).start()

        self.after(1500, self._poll_system_state)

    def _update_media_labels(self, title, artist):
        if title:
            self.track_title_label.configure(text=title)
            self.track_artist_label.configure(
                text=artist if artist else "Unknown Artist"
            )
        else:
            self.track_title_label.configure(text="No active media detected")
            self.track_artist_label.configure(
                text="Play music or video to see info"
            )


if __name__ == "__main__":
    mutex_handle = acquire_single_instance_mutex()
    if mutex_handle is None:
        bring_existing_instance_to_front()
        sys.exit(0)

    start_minimized = "--minimized" in sys.argv
    app = VolumeBoosterProApp(start_minimized=start_minimized)
    app.mainloop()