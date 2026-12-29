import asyncio
import cmath
import math
import re
import urllib.parse
import urllib.request
import warnings
import winreg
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
from tkinter import filedialog, messagebox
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


APP_VERSION = "1.3.9"  # 12/27/26
APP_TITLE = "Volume Booster Pro"
MUTEX_NAME = "Global\\VolumeBoosterPro_SingleInstance_Mutex"
WINDOW_FIND_TITLE = "Volume Booster Pro"
EQ_Q_FACTOR = 2.0


ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")
for _widget in ("CTkButton", "CTkFrame", "CTkOptionMenu", "CTkEntry"):
    ctk.ThemeManager.theme[_widget]["corner_radius"] = 3


def get_bundled_asset_path(filename):
    """Resolves bundled icon/asset files both in dev mode and inside PyInstaller --onefile."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


ACOUSTIC_ENVIRONMENTS = [
    "None",
    "Living Room (Nearfield)",
    "Car Cabin",
    "Studio",
    "Jazz Club",
    "Bathroom (Tile)",
    "Hallway (Corridor)",
    "Parking Garage",
    "Cinema",
    "Drive-In Theater",
    "Concert Hall",
    "Open-Air Amphitheater",
    "Arena / Stadium",
    "Cathedral",
    "Cave / Cavern",
    "Vinyl / Vintage",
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


class Fader(ctk.CTkCanvas):
    """Scaled fader with a rectangular cap. Drop-in for the CTkSlider calls used here."""

    def __init__(self, master, from_, to, command=None, orientation="horizontal",
                 height=14, number_of_steps=None, progress_color="#2f6690", **_):
        self.k = ctk.ScalingTracker.get_widget_scaling(master)
        self.vertical = orientation == "vertical"
        node = master
        while node is not None and getattr(node, "_fg_color", "transparent") == "transparent":
            node = node.master
        bg = getattr(node, "_fg_color", "#e4e5e2")
        if isinstance(bg, (tuple, list)):
            bg = bg[0]
        super().__init__(master, bg=bg, highlightthickness=0, takefocus=1,
                         width=int((34 if self.vertical else 200) * self.k),
                         height=int((height if self.vertical else 24) * self.k))
        self.lo, self.hi, self.command = from_, to, command
        self.step = (to - from_) / (number_of_steps or (to - from_))
        self.value, self.color, self.state = from_, progress_color, "normal"
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        for key, d in (("<Up>", 1), ("<Right>", 1), ("<Down>", -1), ("<Left>", -1)):
            self.bind(key, lambda _e, d=d: self._user(self.value + d * self.step))
        self.bind("<FocusIn>", lambda _e: self._draw(True))
        self.bind("<FocusOut>", lambda _e: self._draw(False))

    def get(self):
        return self.value

    def set(self, value):
        self.value = max(self.lo, min(self.hi, value))
        self._draw()

    def configure(self, cnf=None, **kw):
        self.state = kw.pop("state", self.state)
        self.color = kw.pop("progress_color", self.color)
        if cnf or kw:
            super().configure(cnf, **kw)
        self._draw()

    def _user(self, value):
        if self.state == "disabled":
            return
        value = self.lo + round((value - self.lo) / self.step) * self.step
        self.set(value)
        if self.command:
            self.command(self.value)

    def _drag(self, e):
        self.focus_set()
        pad = 9 * self.k
        if self.vertical:
            r = (self.winfo_height() - pad - e.y) / max(1, self.winfo_height() - 2 * pad)
        else:
            r = (e.x - pad) / max(1, self.winfo_width() - 2 * pad)
        self._user(self.lo + r * (self.hi - self.lo))

    def _draw(self, focus=None):
        if not hasattr(self, "value"):
            return
        self.delete("all")
        k, pad = self.k, 9 * self.k
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:
            return
        focus = self.focus_get() == self if focus is None else focus
        ratio = (self.value - self.lo) / (self.hi - self.lo)
        length = (h if self.vertical else w) - 2 * pad
        cross = (w if self.vertical else h) / 2

        def box(along, across, da, dc, **opts):
            x0, y0, x1, y1 = along - da, across - dc, along + da, across + dc
            if self.vertical:
                x0, y0, x1, y1 = y0, h - x1, y1, h - x0
            self.create_rectangle(x0, y0, x1, y1, **opts)

        for n in range(11):
            box(pad + length * n / 10, cross, 0.5, (10 if n % 5 == 0 else 7) * k, width=0, fill="#8b8f8c")
        box(pad + length / 2, cross, length / 2, 2 * k, width=0, fill="#17191a")
        cap = "#8b8f8c" if self.state == "disabled" else "#26292c"
        pos = pad + length * ratio
        box(pos, cross, 7 * k, 10 * k, fill=cap, outline=self.color if focus else "#0c0d0e", width=2 if focus else 1)
        box(pos, cross, 1, 8 * k, width=0, fill="#f1f2ef")


class CircularGauge(ctk.CTkCanvas):
    """Horizontal output meter, 0-300%. (Name kept so existing calls still work.)"""

    def __init__(self, master, size=130, **kwargs):
        super().__init__(master, width=420, height=92, bg="#17191a", highlightthickness=0, **kwargs)
        self.state = (100, 0, 100, False)
        self.bind("<Configure>", lambda _e: self.draw_gauge(*self.state))

    def draw_gauge(self, percentage, bass_pct=0, width_pct=100, bypassed=False):
        self.state = (percentage, bass_pct, width_pct, bypassed)
        self.delete("all")
        w = self.winfo_width() if self.winfo_width() > 1 else 420
        h = self.winfo_height() if self.winfo_height() > 1 else 92
        main = "Bypassed" if bypassed else "Muted" if percentage == 0 else f"{int(percentage)}%"
        detail = "Unprocessed audio" if bypassed else f"Width {int(width_pct)}%   Bass {int(bass_pct)}%"
        self.create_text(12, h * 0.28, text=main, anchor="w", fill="#f1f2ef", font=("Segoe UI Light", 24))
        self.create_text(w - 12, h * 0.32, text=detail, anchor="e", fill="#9a9fa3", font=("Segoe UI", 9))
        count, gap = 60, 2
        seg = (w - 24) / count
        for i in range(count):
            level = (i + 1) * 300 / count
            lit = not bypassed and level <= percentage
            color = "#c8553d" if level > 200 else "#e0a83c" if level > 100 else "#8fc0a9"
            x = 12 + i * seg
            self.create_rectangle(x, h * 0.52, x + seg - gap, h * 0.72, width=0, fill=color if lit else "#34383b")
        for mark in (0, 100, 200, 300):
            x = 12 + (w - 24) * mark / 300
            anchor = "w" if mark == 0 else "e" if mark == 300 else "center"
            self.create_text(x, h * 0.86, text=str(mark), anchor=anchor, fill="#9a9fa3", font=("Consolas", 8))


class VolumeBoosterProApp(ctk.CTk):
    def __init__(self, start_minimized=False):
        super().__init__()
        comtypes.CoInitialize()

        self.title(f"{APP_TITLE} (v{APP_VERSION})")
        self.geometry("920x760")
        self.resizable(False, False)
        self.configure(fg_color="#c9cbc8")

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
        self._last_ts = 0.0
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
                text="Equalizer APO not detected — click Setup or install APO",
                text_color="#945d00",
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
        draw.ellipse((2, 2, 62, 62), fill="#1c1d1f", outline="#5b93bd", width=4)
        bars = [
            (18, 28, 24, 46, "#3f7cac"),
            (29, 18, 35, 46, "#d9a441"),
            (40, 24, 46, 46, "#5b93bd"),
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

        self._write_neutral_bypass_dsp(reason="EXIT CLEANUP - RESTORED ORIGINAL AUDIO")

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
                    text=f"Auto-loaded profile for: {dev_name[:28]}",
                    text_color="#2f6690",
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
        header.pack(fill="x", padx=18, pady=(12, 6))
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        left = ctk.CTkFrame(body, fg_color="transparent", width=390)
        left.pack(side="left", fill="y", padx=(0, 12))

        ctk.CTkLabel(
            header,
            text="Volume Booster Pro",
            font=("Segoe UI", 18, "bold"),
            text_color="#17191a",
        ).pack(side="left")

        self.ab_btn = ctk.CTkButton(
            header,
            text="Processed",
            width=112,
            height=28,
            font=("Segoe UI", 10, "bold"),
            fg_color="#2f6690",
            hover_color="#24506f",
            command=self.toggle_ab_bypass,
        )
        self.ab_btn.pack(side="right", padx=(3, 0))

        ctk.CTkButton(
            header,
            text="Setup",
            width=64,
            height=28,
            font=("Segoe UI", 10, "bold"),
            fg_color="#33373b",
            hover_color="#4a4f54",
            command=self.open_apo_device_selector,
        ).pack(side="right", padx=3)

        if HAS_TRAY:
            ctk.CTkButton(
                header,
                text="Hide",
                width=62,
                height=28,
                font=("Segoe UI", 10, "bold"),
                fg_color="#33373b",
                hover_color="#4a4f54",
                command=self.hide_to_tray,
            ).pack(side="right", padx=3)

        gauge_card = ctk.CTkFrame(left, fg_color="#e4e5e2", corner_radius=2)
        gauge_card.pack(fill="x")

        self.device_badge = ctk.CTkLabel(
            gauge_card,
            text=f"Active Output: {self.current_device_name}",
            font=("Segoe UI", 11, "bold"),
            text_color="#1f4e70",
        )
        self.device_badge.pack(pady=(8, 0))

        self.gauge = CircularGauge(gauge_card, size=130)
        self.gauge.pack(fill="x", padx=8, pady=(4, 2))

        self.status_label = ctk.CTkLabel(
            gauge_card,
            text="Live DSP Active",
            font=("Segoe UI", 10, "bold"),
            text_color="#2f6690",
        )
        self.status_label.pack(pady=(0, 6))

        preset_bar = ctk.CTkFrame(gauge_card, fg_color="#d8d9d6", corner_radius=2)
        preset_bar.pack(fill="x", padx=12, pady=(0, 10))

        ctk.CTkLabel(
            preset_bar,
            text="Preset:",
            font=("Segoe UI", 11, "bold"),
            text_color="#4d5256",
        ).pack(side="left", padx=(10, 6), pady=6)

        self.preset_dropdown = ctk.CTkOptionMenu(
            preset_bar,
            values=list(self.presets.keys()),
            width=150,
            height=28,
            fg_color="#33373b",
            button_color="#2f6690",
            font=("Segoe UI", 11, "bold"),
            command=self.on_select_preset,
        )
        self.preset_dropdown.set("Default Flat")
        self.preset_dropdown.pack(side="left", padx=4, pady=6)

        ctk.CTkButton(
            preset_bar,
            text="Save",
            width=64,
            height=28,
            font=("Segoe UI", 11, "bold"),
            fg_color="#2f6690",
            hover_color="#24506f",
            command=self.open_save_preset_dialog,
        ).pack(side="left", padx=4, pady=6)

        ctk.CTkButton(
            preset_bar,
            text="Delete",
            width=60,
            height=28,
            font=("Segoe UI", 12),
            fg_color="#8f3d2e",
            hover_color="#743225",
            command=self.delete_selected_preset,
        ).pack(side="right", padx=(2, 8), pady=6)

        self.tabview = ctk.CTkTabview(
            body,
            fg_color="#e4e5e2",
            segmented_button_fg_color="#33373b",
            segmented_button_selected_color="#2f6690",
            corner_radius=2,
        )
        self.tabview.pack(side="left", fill="both", expand=True)

        self.tab_main = self.tabview.add("Gain and space")
        self.tab_eq = self.tabview.add("Equalizer")
        self.tab_smart = self.tabview.add("Protection")
        self.tab_about = self.tabview.add("About")

        self._build_main_spatial_tab()
        self._build_eq_tab()
        self._build_smart_tab()
        self._build_about_tab()

        media_card = ctk.CTkFrame(left, fg_color="#e4e5e2", corner_radius=2)
        media_card.pack(side="bottom", fill="x")

        info_row = ctk.CTkFrame(media_card, fg_color="transparent")
        info_row.pack(fill="x", padx=14, pady=(8, 6))

        text_col = ctk.CTkFrame(info_row, fg_color="transparent")
        text_col.pack(side="left", fill="x", expand=True)

        self.track_title_label = ctk.CTkLabel(
            text_col,
            text="No active media detected",
            wraplength=170,
            font=("Segoe UI", 12, "bold"),
            text_color="#17191a",
            anchor="w",
        )
        self.track_title_label.pack(fill="x")

        self.track_artist_label = ctk.CTkLabel(
            text_col,
            text="Play music or video to control playback",
            wraplength=170,
            font=("Segoe UI", 10),
            text_color="#4d5256",
            anchor="w",
        )
        self.track_artist_label.pack(fill="x")

        btn_col = ctk.CTkFrame(info_row, fg_color="transparent")
        btn_col.pack(side="right")

        ctk.CTkButton(
            btn_col,
            text="Prev",
            width=48,
            height=32,
            fg_color="#33373b",
            command=lambda: self._trigger_media_action("prev"),
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_col,
            text="Play",
            width=46,
            height=32,
            fg_color="#2f6690",
            command=lambda: self._trigger_media_action("play_pause"),
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_col,
            text="Next",
            width=48,
            height=32,
            fg_color="#33373b",
            command=lambda: self._trigger_media_action("next"),
        ).pack(side="left", padx=2)

    def _add_slider_row(self, parent, label_text, from_, to_, init_val, color, callback, unit="%"):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(2, 0))

        ctk.CTkLabel(
            row, text=label_text, font=("Segoe UI", 11, "bold"), text_color="#17191a"
        ).pack(side="left")

        val_lbl = ctk.CTkLabel(
            row, text=f"{int(init_val)}{unit}", font=("Segoe UI", 11, "bold"), text_color=color
        )
        val_lbl.pack(side="right")

        slider = Fader(
            parent,
            from_=from_,
            to=to_,
            number_of_steps=int(to_ - from_),
            height=14,
            progress_color=color,
            button_color="#17191a",
            command=callback,
        )
        slider.set(init_val)
        slider.pack(fill="x", padx=10, pady=(1, 2))
        return slider, val_lbl

    def _format_bass_label(self, val):
        bass_db = round(14.0 * (val / 100.0), 1)
        return f"{val}% (+{bass_db} dB)"

    def _build_main_spatial_tab(self):
        self.sys_slider, self.sys_vol_label = self._add_slider_row(
            self.tab_main, "System Volume", 0, 100, self.sys_vol, "#2f6690", self.on_sys_volume_change
        )
        self.boost_slider, self.boost_vol_label = self._add_slider_row(
            self.tab_main, "Boost", 100, 300, 100, "#945d00", self.on_boost_change
        )
        self.bass_slider, self.bass_vol_label = self._add_slider_row(
            self.tab_main, "Bass", 0, 150, 0, "#2f6690", self.on_bass_change
        )
        self.bass_vol_label.configure(text=self._format_bass_label(0))

        q_frame = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        q_frame.pack(fill="x", padx=10, pady=3)

        self.mute_btn = ctk.CTkButton(
            q_frame, text="Mute", width=65, height=26, fg_color="#33373b", command=self.toggle_mute
        )
        self.mute_btn.pack(side="left", padx=(0, 4))

        for pct in [50, 100, 150, 200]:
            ctk.CTkButton(
                q_frame,
                text=f"{pct}%",
                width=54,
                height=26,
                fg_color="#33373b",
                command=lambda p=pct: self.apply_volume_preset(p),
            ).pack(side="left", padx=2)

        ctk.CTkButton(
            q_frame,
            text="300%",
            width=58,
            height=26,
            fg_color="#8f3d2e",
            command=lambda: self.apply_volume_preset(300),
        ).pack(side="right")

        ctk.CTkLabel(
            self.tab_main,
            text="Spatial",
            font=("Segoe UI", 10, "bold"),
            text_color="#1f4e70",
        ).pack(pady=(4, 0))

        self.width_slider, self.width_label = self._add_slider_row(
            self.tab_main, "Stereo Width (3D Soundstage)", 0, 200, 100, "#2f6690", self.on_spatial_param_change
        )
        self.crossfeed_slider, self.crossfeed_label = self._add_slider_row(
            self.tab_main, "Headphone Crossfeed", 0, 100, 0, "#2f6690", self.on_spatial_param_change
        )
        self.distance_slider, self.distance_label = self._add_slider_row(
            self.tab_main, "Virtual Distance (Air & Depth)", 0, 100, 0, "#2f6690", self.on_spatial_param_change
        )
        self.elevation_slider, self.elevation_label = self._add_slider_row(
            self.tab_main, "Height / Elevation (HRTF)", 0, 100, 0, "#2f6690", self.on_spatial_param_change
        )
        self.center_slider, self.center_label = self._add_slider_row(
            self.tab_main, "Center Dialogue Focus", 0, 100, 0, "#2f6690", self.on_spatial_param_change
        )

        room_card = ctk.CTkFrame(self.tab_main, fg_color="#d8d9d6", corner_radius=2)
        room_card.pack(fill="x", padx=8, pady=(5, 2))

        room_row = ctk.CTkFrame(room_card, fg_color="transparent")
        room_row.pack(fill="x", padx=8, pady=(6, 2))

        ctk.CTkLabel(
            room_row,
            text="Acoustic Environment:",
            font=("Segoe UI", 11, "bold"),
            text_color="#17191a",
        ).pack(side="left")

        self.room_dropdown = ctk.CTkOptionMenu(
            room_row,
            values=ACOUSTIC_ENVIRONMENTS,
            width=180,
            height=26,
            fg_color="#33373b",
            button_color="#4a4f54",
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
            "#1f4e70",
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
                fg_color="#33373b",
                hover_color="#2f6690",
                command=lambda c=curve: self.apply_eq_curve(c),
            ).pack(side="left", padx=2)

        bands_frame = ctk.CTkFrame(self.tab_eq, fg_color="transparent")
        bands_frame.pack(fill="both", expand=True, padx=4, pady=4)

        for freq in self.eq_freqs:
            col = ctk.CTkFrame(bands_frame, fg_color="transparent")
            col.pack(side="left", fill="y", expand=True)

            val_lbl = ctk.CTkLabel(
                col, text="0dB", font=("Segoe UI", 9, "bold"), text_color="#4d5256"
            )
            val_lbl.pack()

            slider = Fader(
                col,
                from_=-12,
                to=12,
                number_of_steps=48,
                orientation="vertical",
                height=225,
                progress_color="#2f6690",
                command=lambda v, f=freq: self.on_eq_band_change(f, v),
            )
            slider.set(0)
            slider.pack(pady=4)

            freq_lbl = f"{freq // 1000}k" if freq >= 1000 else str(freq)
            ctk.CTkLabel(
                col, text=freq_lbl, font=("Segoe UI", 9, "bold"), text_color="#17191a"
            ).pack()

            self.eq_sliders[freq] = slider
            self.eq_val_labels[freq] = val_lbl

    def _build_smart_tab(self):
        clip_card = ctk.CTkFrame(self.tab_smart, fg_color="#d8d9d6", corner_radius=2)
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
            text_color="#4d5256",
            wraplength=380,
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 8))

        app_card = ctk.CTkFrame(self.tab_smart, fg_color="#d8d9d6", corner_radius=2)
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
            text_color="#1f4e70",
        )
        self.detected_app_label.pack(anchor="w", padx=12, pady=(0, 6))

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
            fg_color="#33373b",
            button_color="#2f6690",
            font=("Segoe UI", 10, "bold"),
        )
        self.app_selector_dropdown.set(initial_apps[0])
        self.app_selector_dropdown.pack(side="left", padx=(2, 4))

        ctk.CTkButton(
            picker_row,
            text="Refresh",
            width=70,
            height=26,
            font=("Segoe UI", 11, "bold"),
            fg_color="#33373b",
            hover_color="#4a4f54",
            command=self._refresh_selectable_apps,
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            picker_row,
            text="Ignore App",
            width=92,
            height=26,
            font=("Segoe UI", 10, "bold"),
            fg_color="#4a4e55",
            hover_color="#4a4f54",
            command=self._ignore_selected_app,
        ).pack(side="right", padx=(2, 2))

        bind_row = ctk.CTkFrame(app_card, fg_color="transparent")
        bind_row.pack(fill="x", padx=10, pady=(4, 4))

        self.app_target_preset_dropdown = ctk.CTkOptionMenu(
            bind_row,
            values=list(self.presets.keys()),
            width=215,
            height=26,
            fg_color="#33373b",
            button_color="#2f6690",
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
            fg_color="#2f6690",
            hover_color="#24506f",
            command=self._bind_selected_app_profile,
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            bind_row,
            text="Delete",
            width=60,
            height=26,
            font=("Segoe UI", 11),
            fg_color="#8f3d2e",
            hover_color="#743225",
            command=self._remove_selected_app_binding,
        ).pack(side="right", padx=(2, 2))

        self.app_rules_summary = ctk.CTkLabel(
            app_card,
            text="",
            font=("Segoe UI", 9),
            text_color="#4d5256",
            wraplength=390,
            justify="left",
        )
        self.app_rules_summary.pack(anchor="w", padx=12, pady=(4, 8))
        self._update_app_rules_summary()

    def _update_app_rules_summary(self):
        if not hasattr(self, "app_rules_summary"):
            return
        if self.app_bindings:
            pairs = [f"{app} -> {preset}" for app, preset in sorted(self.app_bindings.items())]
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
            text=f"Bound '{app_name}' -> '{target_preset}'", text_color="#1f4e70"
        )

    def _remove_selected_app_binding(self):
        app_name = self.app_selector_dropdown.get().strip().lower()
        if app_name in self.app_bindings:
            del self.app_bindings[app_name]
            self._save_app_profiles()
            self._update_app_rules_summary()
            self.status_label.configure(
                text=f"Removed rule for '{app_name}'", text_color="#4d5256"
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
            text=f"Ignored non-audio app: '{app_name}'", text_color="#945d00"
        )

    def _build_about_tab(self):
        hero_card = ctk.CTkFrame(self.tab_about, fg_color="#d8d9d6", corner_radius=12)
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
            text_color="#17191a",
        ).pack(pady=(4, 1))

        ctk.CTkLabel(
            hero_card,
            text=f"Version {APP_VERSION}  •  Equalizer and spatial processing",
            font=("Segoe UI", 11, "bold"),
            text_color="#1f4e70",
        ).pack(pady=(0, 8))

        author_badge = ctk.CTkFrame(hero_card, fg_color="#e4e5e2", corner_radius=8)
        author_badge.pack(padx=20, pady=(2, 12), fill="x")

        ctk.CTkLabel(
            author_badge,
            text="Coded by 'E.G.Kane' 2026",
            font=("Segoe UI", 14, "bold"),
            text_color="#2f6690",
        ).pack(pady=8)

        details_card = ctk.CTkFrame(self.tab_about, fg_color="#d8d9d6", corner_radius=12)
        details_card.pack(fill="both", expand=True, padx=12, pady=(4, 10))

        ctk.CTkLabel(
            details_card,
            text="SYSTEM & DSP ARCHITECTURE",
            font=("Segoe UI", 10, "bold"),
            text_color="#4d5256",
        ).pack(anchor="w", padx=14, pady=(10, 4))

        specs_text = (
            "• Gain & Low-End: Up to 300% tandem output boost + multi-stage sub-bass slam with smart anti-clipping headroom protection.\n"
            "• Spatial Audio Engine: Stereo width expansion, headphone crossfeed, HRTF elevation, center dialogue focus, and 16 scalable acoustic environments.\n"
            "• Precision EQ & Profiles: 10-band graphic + 5-band parametric EQ, AutoEq headphone library, true-identity A/B bypass, and clean exit audio restoration."
        )
        ctk.CTkLabel(
            details_card,
            text=specs_text,
            font=("Segoe UI", 10),
            text_color="#17191a",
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
                    text=f"Could not launch APO Setup: {e}",
                    text_color="#945d00",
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
            text=f"Saved '{clean_name}' as default for this device",
            text_color="#1f4e70",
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
            progress_color="#945d00" if self.bass_boost > 100 else "#2f6690"
        )
        self.bass_vol_label.configure(
            text=self._format_bass_label(self.bass_boost),
            text_color="#945d00" if self.bass_boost > 100 else "#2f6690",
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
            text=f"Loaded '{preset_name}' for {self.current_device_name[:24]}",
            text_color="#2f6690",
        )

    def delete_selected_preset(self):
        selected = self.preset_dropdown.get()
        if selected in DEFAULT_PRESETS:
            self.status_label.configure(
                text="Built-in starter presets cannot be deleted",
                text_color="#945d00",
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
                text=f"Deleted preset: '{selected}'", text_color="#4d5256"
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
            self.ab_btn.configure(text="Bypassed", fg_color="#6b7280")
        else:
            self.ab_btn.configure(text="Processed", fg_color="#2f6690")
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
            progress_color="#945d00" if val > 100 else "#2f6690"
        )
        self.bass_vol_label.configure(
            text=self._format_bass_label(val),
            text_color="#945d00" if val > 100 else "#2f6690",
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
            self.env_intensity_slider.configure(state="disabled", progress_color="#4a4e55")
            self.env_intensity_label.configure(text="Off", text_color="#6b7280")
        else:
            self.env_intensity_slider.configure(state="normal", progress_color="#1f4e70")
            self.env_intensity_label.configure(
                text=f"{self.room_intensity}%", text_color="#1f4e70"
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
        """Monotonically bumps apo_live.txt timestamp so Equalizer APO never skips a reload."""
        if not os.path.exists(self.apo_config_path):
            return
        try:
            self._reload_seq += 1
            self._last_ts = max(time.time(), getattr(self, "_last_ts", 0.0) + 0.05)
            os.utime(self.apo_config_path, (self._last_ts, self._last_ts))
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
            with open(self.apo_config_path, "w", encoding="ascii", errors="ignore") as f:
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
                        text="A/B Bypass Active — Listening to Raw Audio",
                        text_color="#4d5256",
                    )
                return
            else:
                if hasattr(self, "status_label") and os.path.isdir(self.apo_dir):
                    self.status_label.configure(
                        text=f"Live DSP Active ({self.current_preset_name})",
                        text_color="#2f6690",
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

                elif self.room_mode == "Living Room (Nearfield)":
                    wet = round(min(0.32, 0.16 * env_scale), 3)
                    dry = round(1.0 - (wet * 0.35), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(0.55 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 180 Hz Gain {round(1.5 * env_scale, 2)} dB Q 0.90")
                    lines.append(f"Filter: ON PK Fc 2400 Hz Gain {round(1.5 * env_scale, 2)} dB Q 1.10")
                    lines.append(f"Filter: ON HSC Fc 9500 Hz Gain {round(-1.2 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Jazz Club":
                    wet = round(min(0.55, 0.30 * env_scale), 3)
                    dry = round(max(0.68, 0.85 - (0.06 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(6.5 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(11.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 250 Hz Gain {round(3.5 * env_scale, 2)} dB Q 0.90")
                    lines.append(f"Filter: ON PK Fc 1800 Hz Gain {round(2.0 * env_scale, 2)} dB Q 1.10")
                    lines.append(f"Filter: ON HSC Fc 7500 Hz Gain {round(-3.0 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Parking Garage":
                    wet = round(min(0.82, 0.52 * env_scale), 3)
                    dry = round(max(0.54, 0.72 - (0.08 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(36.0 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(54.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append("Filter: ON HP Fc 110 Hz Q 0.707")
                    lines.append(f"Filter: ON PK Fc 700 Hz Gain {round(4.5 * env_scale, 2)} dB Q 2.40")
                    lines.append(f"Filter: ON PK Fc 1800 Hz Gain {round(5.0 * env_scale, 2)} dB Q 2.20")
                    lines.append(f"Filter: ON HSC Fc 6000 Hz Gain {round(-3.5 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Drive-In Theater":
                    wet = round(min(0.60, 0.34 * env_scale), 3)
                    dry = round(max(0.65, 0.80 - (0.06 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(26.0 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(38.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append("Filter: ON HP Fc 95 Hz Q 0.707")
                    lines.append(f"Filter: ON PK Fc 2400 Hz Gain {round(3.5 * env_scale, 2)} dB Q 1.00")
                    lines.append(f"Filter: ON HSC Fc 7500 Hz Gain {round(-2.5 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Open-Air Amphitheater":
                    side_neg = round(-0.28 * env_scale, 3)
                    main_pos = round(1.0 + (0.08 * env_scale), 3)
                    lines.append(f"Copy: L={main_pos}*L+{side_neg}*R R={main_pos}*R+{side_neg}*L")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(4.5 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 85 Hz Gain {round(2.5 * env_scale, 2)} dB Q 0.85")
                    lines.append(f"Filter: ON PK Fc 3200 Hz Gain {round(1.5 * env_scale, 2)} dB Q 0.90")
                    lines.append(f"Filter: ON HSC Fc 10500 Hz Gain {round(-2.0 * env_scale, 2)} dB Q 0.70")

                elif self.room_mode == "Cave / Cavern":
                    wet = round(min(0.88, 0.62 * env_scale), 3)
                    dry = round(max(0.48, 0.68 - (0.08 * (env_scale - 1.0))), 3)
                    lines.append(f"Copy: L={dry}*L+{wet}*R R={dry}*R+{wet}*L")
                    lines.append("Channel: L")
                    lines.append(f"Delay: {round(75.0 * env_scale, 2)} ms")
                    lines.append("Channel: R")
                    lines.append(f"Delay: {round(120.0 * env_scale, 2)} ms")
                    lines.append("Channel: all")
                    lines.append(f"Filter: ON PK Fc 120 Hz Gain {round(5.5 * env_scale, 2)} dB Q 1.20")
                    lines.append(f"Filter: ON HSC Fc 3500 Hz Gain {round(-7.0 * env_scale, 2)} dB Q 0.65")

                elif self.room_mode == "Vinyl / Vintage":
                    lines.append("Copy: L=0.78*L+0.22*R R=0.78*R+0.22*L")
                    lines.append("Channel: all")
                    lines.append("Filter: ON HP Fc 110 Hz Q 0.707")
                    lines.append(f"Filter: ON PK Fc 900 Hz Gain {round(3.5 * env_scale, 2)} dB Q 0.80")
                    lines.append(f"Filter: ON PK Fc 2600 Hz Gain {round(2.0 * env_scale, 2)} dB Q 1.10")
                    lines.append(f"Filter: ON LP Fc {max(4500, int(11000 - 3000 * env_scale))} Hz Q 0.707")

            if bass_db > 0:
                sub_thump = round(5.5 * bass_ratio, 2)
                kick_punch = round(3.5 * bass_ratio, 2)
                lines.append(f"Filter: ON LSC Fc 90 Hz Gain {round(bass_db, 2)} dB Q 0.70")
                lines.append(f"Filter: ON PK Fc 55 Hz Gain {sub_thump} dB Q 1.10")
                lines.append(f"Filter: ON PK Fc 115 Hz Gain {kick_punch} dB Q 1.00")

            for freq, gain in self.eq_gains.items():
                if gain != 0.0:
                    lines.append(f"Filter: ON PK Fc {freq} Hz Gain {gain} dB Q {EQ_Q_FACTOR:.2f}")

            with open(self.apo_config_path, "w", encoding="ascii", errors="ignore") as f:
                f.write("\n".join(lines) + "\n")

            self._trigger_apo_reload()
        except Exception as e:
            print(f"APO DSP write error: {e}")

    def _sync_ui_states(self):
        if self.is_muted:
            self.mute_btn.configure(text="Unmute", fg_color="#8f3d2e")
            self.gauge.draw_gauge(0, 0, 100, self.is_bypassed)
        else:
            self.mute_btn.configure(text="Mute", fg_color="#33373b")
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
                self.device_badge.configure(text=f"Active Output: {new_dev_name}")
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


class App137(VolumeBoosterProApp):
    """1.3.7: safety cap, output meter, hotkeys, startup, import/export, balance, EQ curve."""
    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    PRESET_KEYS = {"boost_vol": (100, 300), "bass_boost": (0, 150), "stereo_width": (0, 200),
                   "crossfeed": (0, 100), "distance": (0, 100), "elevation": (0, 100),
                   "center_focus": (0, 100), "room_intensity": (0, 200)}

    def _build_ui(self):
        self.x_path = os.path.join(self.base_dir, "extras.json")
        self.x = self._load_json(self.x_path, {"cap": 200, "balance": 0, "hotkeys": True, "correction": []})
        self._meter_dev, self._meter_name, self._clip_until, self._curve_state = None, None, 0, None
        self._keys = []
        super()._build_ui()
        self.geometry("920x800")

        tab = self.tabview.add("Tools")

        def label(text):
            w = ctk.CTkLabel(tab, text=text, anchor="w", justify="left", wraplength=440)
            w.pack(fill="x", padx=12, pady=(8, 0))
            return w

        def button(text, command):
            ctk.CTkButton(tab, text=text, command=command).pack(anchor="w", padx=12, pady=3)

        def slider(lo, hi, value, command):
            f = Fader(tab, lo, hi, command=command)
            f.pack(fill="x", padx=12)
            f.set(value)
            return f

        self.cap_label = label(f"Maximum boost: {self.x['cap']}%")
        self.cap_fader = slider(100, 300, self.x["cap"], self._set_cap)
        self.bal_label = label(self._balance_text())
        slider(-100, 100, self.x["balance"], self._set_balance)

        self.hot_switch = ctk.CTkSwitch(tab, text="Global hotkeys: Ctrl+Alt+Up, Down, M (mute), B (bypass), F (footsteps)",
                                        command=self._toggle_hotkeys)
        self.hot_switch.pack(anchor="w", padx=12, pady=8)
        self.start_switch = ctk.CTkSwitch(tab, text="Start with Windows, minimized", command=self._toggle_startup)
        self.start_switch.pack(anchor="w", padx=12, pady=4)
        if self._startup_enabled():
            self.start_switch.select()
        self.x_status = label("")
        button("Export presets", self._export_presets)
        button("Import presets", self._import_presets)
        button("Import headphone correction (.txt)", self._import_correction)
        button("Remove headphone correction", lambda: self._set_correction([]))

        self.live = ctk.CTkCanvas(self.gauge.master, height=26, bg="#17191a", highlightthickness=0)
        self.live.pack(fill="x", padx=8, pady=(0, 6), after=self.gauge)

        first = self.tab_eq.winfo_children()[0]
        self.curve = ctk.CTkCanvas(self.tab_eq, height=150, bg="#17191a", highlightthickness=0)
        self.curve.pack(fill="x", padx=8, pady=4, before=first)
        self.curve.bind("<Button-1>", self._drag_curve)
        self.curve.bind("<B1-Motion>", self._drag_curve)

        if self.x["hotkeys"]:
            self.hot_switch.select()
            self._start_hotkeys()
        self.after(300, self._tick)

    def _set_volume_tandem(self, sys_pct, boost_pct, **kw):
        if boost_pct > self.x["cap"]:
            boost_pct, kw["update_sliders"] = self.x["cap"], True
        super()._set_volume_tandem(sys_pct, boost_pct, **kw)

    def _set_cap(self, value):
        value = int(value)
        if value > 200 and self.x["cap"] <= 200:
            if not messagebox.askyesno("Raise the limit?", "Boost above 200% can damage hearing and speakers. Allow it?"):
                value = 200
            self.cap_fader.set(value)
        self.x["cap"] = value
        self.cap_label.configure(text=f"Maximum boost: {value}%")
        self._save_json(self.x_path, self.x)
        if self.boost_vol > value:
            self._set_volume_tandem(self.sys_vol, value, immediate_dsp=True)

    def _apply_apo_dsp(self):
        if self.boost_vol > self.x["cap"]:
            self.boost_vol = self.x["cap"]
            self.boost_slider.set(self.boost_vol)
            self.boost_vol_label.configure(text=f"{self.boost_vol}%")
            self._sync_ui_states()
        super()._apply_apo_dsp()
        bal = self.x["balance"]
        if self.is_bypassed or not os.path.isdir(self.apo_dir) or not (bal or self.x["correction"]):
            return
        lines = ["Channel: all"] + self.x["correction"]
        if bal:
            side = "L" if bal > 0 else "R"
            lines += [f"Channel: {side}", f"Preamp: {-abs(bal) * 0.12:.1f} dB", "Channel: all"]
        try:
            with open(self.apo_config_path, "a", encoding="ascii", errors="ignore") as f:
                f.write("\n".join(lines) + "\n")
            self._trigger_apo_reload()
        except OSError as e:
            self.x_status.configure(text=f"Could not write to Equalizer APO: {e}")

    def _balance_text(self):
        b = self.x["balance"]
        return "Balance: centre" if b == 0 else f"Balance: {abs(b)}% toward {'right' if b > 0 else 'left'}"

    def _set_balance(self, value):
        self.x["balance"] = int(value)
        self.bal_label.configure(text=self._balance_text())
        self._save_json(self.x_path, self.x)
        self._schedule_apo_dsp()

    def _startup_enabled(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                winreg.QueryValueEx(k, "VolumeBoosterPro")
            return True
        except OSError:
            return False

    def _toggle_startup(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if self.start_switch.get():
                    exe = sys.executable.replace("python.exe", "pythonw.exe")
                    script = "" if getattr(sys, "frozen", False) else f' "{os.path.abspath(__file__)}"'
                    winreg.SetValueEx(k, "VolumeBoosterPro", 0, winreg.REG_SZ, f'"{exe}"{script} --minimized')
                else:
                    winreg.DeleteValue(k, "VolumeBoosterPro")
        except OSError as e:
            self.x_status.configure(text=f"Could not change startup setting: {e}")

    def _export_presets(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Presets", "*.json")])
        if path:
            self._save_json(path, self.presets)
            self.x_status.configure(text="Presets exported.")

    def _import_presets(self):
        path = filedialog.askopenfilename(filetypes=[("Presets", "*.json")])
        if not path:
            return
        added = 0
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            for name, p in data.items():
                if name in self.presets:
                    continue
                clean = {k: int(max(lo, min(hi, p[k]))) for k, (lo, hi) in self.PRESET_KEYS.items() if k in p}
                if p.get("room_mode") in ACOUSTIC_ENVIRONMENTS:
                    clean["room_mode"] = p["room_mode"]
                if len(p.get("eq_gains", [])) == 10:
                    clean["eq_gains"] = [max(-12, min(12, float(g))) for g in p["eq_gains"]]
                self.presets[name] = clean
                added += 1
        except (OSError, ValueError, TypeError, AttributeError):
            self.x_status.configure(text="That file is not a valid preset file.")
            return
        self._save_json(self.presets_file_path, self.presets)
        self.preset_dropdown.configure(values=list(self.presets.keys()))
        self.x_status.configure(text=f"Imported {added} new presets.")

    def _import_correction(self):
        path = filedialog.askopenfilename(filetypes=[("Equalizer APO text", "*.txt")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="ignore") as f:
                raw = [ln.strip() for ln in f]
        except OSError:
            raw = []
        keep = [ln for ln in raw if ln.startswith(("Filter", "GraphicEQ:"))
                or (ln.startswith("Preamp:") and "-" in ln)]
        if not any(ln.startswith(("Filter", "GraphicEQ:")) for ln in keep):
            self.x_status.configure(text="No filters found in that file.")
            return
        self._set_correction(keep)

    def _set_correction(self, lines):
        self.x["correction"] = lines
        self._save_json(self.x_path, self.x)
        self.x_status.configure(text="Headphone correction on." if lines else "Headphone correction off.")
        self._apply_apo_dsp()

    def _start_hotkeys(self):
        stop = threading.Event()
        self._hot_stop = stop

        def worker():
            user32, msg = ctypes.windll.user32, wintypes.MSG()
            ok = [user32.RegisterHotKey(None, i, 0x0001 | 0x0002, vk)
                  for i, vk in enumerate((0x26, 0x28, 0x4D, 0x42, 0x46), 1)]
            if not all(ok):
                self._keys.append(0)
            while not stop.is_set():
                while user32.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
                    self._keys.append(msg.wParam)
                time.sleep(0.05)
            for i in range(1, 6):
                user32.UnregisterHotKey(None, i)

        threading.Thread(target=worker, daemon=True).start()

    def _toggle_hotkeys(self):
        self.x["hotkeys"] = bool(self.hot_switch.get())
        self._save_json(self.x_path, self.x)
        if self.x["hotkeys"]:
            self._start_hotkeys()
        else:
            self._hot_stop.set()

    def _handle_key(self, key):
        total = self.sys_vol if self.sys_vol < 100 else self.boost_vol
        if key in (1, 2):
            self.apply_volume_preset(max(0, min(300, total + (10 if key == 1 else -10))))
        elif key == 3:
            self.toggle_mute()
        elif key == 4:
            self.toggle_ab_bypass()
        else:
            self.x_status.configure(text="Some hotkeys are already used by another program.")

    def _peak(self):
        try:
            if self._meter_dev is None or self._meter_name != self.current_device_name:
                dev = AudioUtilities.GetSpeakers()
                raw = getattr(dev, "_dev", dev).Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
                self._meter_dev = cast(raw, POINTER(IAudioMeterInformation))
                self._meter_name = self.current_device_name
            return self._meter_dev.GetPeakValue()
        except Exception:
            self._meter_dev = None
            return None

    def _tick(self):
        while self._keys:
            self._handle_key(self._keys.pop(0))
        peak, c = self._peak(), self.live
        w = max(c.winfo_width(), 100)
        c.delete("all")
        if peak is None:
            c.create_text(12, 13, text="Level unavailable", anchor="w", fill="#9a9fa3")
        else:
            if peak >= 0.99:
                self._clip_until = time.time() + 1.5
            db = 20 * math.log10(max(peak, 0.001))
            c.create_rectangle(12, 9, w - 62, 17, width=0, fill="#34383b")
            c.create_rectangle(12, 9, 12 + (w - 74) * (db + 60) / 60, 17, width=0, fill="#8fc0a9")
            c.create_text(w - 10, 13, text="CLIP", anchor="e",
                          fill="#ff5a3c" if time.time() < self._clip_until else "#4a4e52")
        self._draw_curve()
        self.after(60, self._tick)

    def _curve_x(self, freq, w):
        return 34 + (w - 46) * math.log(freq / 20) / math.log(1000)

    def _draw_curve(self):
        c = self.curve
        w, h = c.winfo_width(), c.winfo_height()
        state = (w, h, tuple(self.eq_gains[f] for f in self.eq_freqs))
        if state == self._curve_state or w < 50:
            return
        self._curve_state = state
        c.delete("all")
        y = lambda db: h / 2 - db * (h / 2 - 8) / 18
        for db in (-12, 0, 12):
            c.create_line(34, y(db), w - 12, y(db), fill="#34383b")
            c.create_text(28, y(db), text=f"{db:+d}", anchor="e", fill="#9a9fa3")
        points = []
        for i in range(121):
            freq, total = 20 * 1000 ** (i / 120), 0.0
            z = cmath.exp(-2j * math.pi * freq / 48000)
            for f0 in self.eq_freqs:
                amp = 10 ** (self.eq_gains[f0] / 40)
                w0 = 2 * math.pi * f0 / 48000
                al, co = math.sin(w0) / (2 * EQ_Q_FACTOR), math.cos(w0)
                num = (1 + al * amp) - 2 * co * z + (1 - al * amp) * z * z
                den = (1 + al / amp) - 2 * co * z + (1 - al / amp) * z * z
                total += 20 * math.log10(abs(num / den))
            points += [self._curve_x(freq, w), y(max(-18, min(18, total)))]
        c.create_line(*points, fill="#e0a83c", width=2)
        for f0 in self.eq_freqs:
            px, py = self._curve_x(f0, w), y(self.eq_gains[f0])
            c.create_oval(px - 4, py - 4, px + 4, py + 4, fill="#f1f2ef", width=0)

    def _drag_curve(self, e):
        w, h = self.curve.winfo_width(), self.curve.winfo_height()
        f0 = min(self.eq_freqs, key=lambda f: abs(self._curve_x(f, w) - e.x))
        gain = round(max(-12, min(12, (h / 2 - e.y) * 18 / (h / 2 - 8))) * 2) / 2
        self.eq_sliders[f0].set(gain)
        self.on_eq_band_change(f0, gain)


class App138(App137):
    """1.3.8: parametric EQ, headphone library, output picker, night mode, large response curve."""
    AUTOEQ = "https://raw.githubusercontent.com/jaakkopasanen/AutoEq/master/results/"

    def _build_ui(self):
        super()._build_ui()
        self.x.setdefault("night", False)
        self.x.setdefault("para", [["PK", f, 0.0, 1.0] for f in (80, 250, 1000, 4000, 10000)])
        self.geometry("960x840")

        self.curve.destroy()
        self.curve = ctk.CTkCanvas(self.gauge.master.master, height=240, bg="#111416", highlightthickness=0)
        self.curve.pack(fill="both", expand=True, pady=10)
        self.curve.bind("<Button-1>", self._drag_curve)
        self.curve.bind("<B1-Motion>", self._drag_curve)
        self._curve_state = None

        self.tabview.configure(segmented_button_fg_color="#26292c", segmented_button_unselected_color="#4a4f54",
                               segmented_button_selected_color="#0f7c8c", text_color="#ffffff")
        tab = self.tabview.add("Studio")

        def row():
            f = ctk.CTkFrame(tab, fg_color="transparent")
            f.pack(fill="x", padx=8, pady=4)
            return f

        def add(widget):
            widget.pack(side="left", padx=3)
            return widget

        r = row()
        add(ctk.CTkLabel(r, text="Output"))
        try:
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="COMError attempting to get property")
                self.devices = {d.FriendlyName: d.id for d in AudioUtilities.GetAllDevices()
                                if d.FriendlyName and d.id.startswith("{0.0.0.") and "Active" in str(d.state)}
        except Exception:
            self.devices = {}
        menu = add(ctk.CTkOptionMenu(r, values=list(self.devices) or ["No devices found"],
                                     width=320, command=self._pick_device))
        menu.set(self.current_device_name)

        self.night_switch = ctk.CTkSwitch(row(), text="Night mode: less deep bass, clearer voices",
                                          command=self._toggle_night)
        self.night_switch.pack(side="left")
        if self.x["night"]:
            self.night_switch.select()

        add(ctk.CTkLabel(row(), text="Parametric EQ: type, frequency (Hz), gain (dB), Q"))
        self.para_rows = []
        for kind, freq, gain, q in self.x["para"]:
            r = row()
            menu = add(ctk.CTkOptionMenu(r, values=["PK", "LSC", "HSC"], width=80))
            menu.set(kind)
            entries = []
            for value in (freq, gain, q):
                e = add(ctk.CTkEntry(r, width=90))
                e.insert(0, f"{value:g}")
                entries.append(e)
            self.para_rows.append((menu, entries))
        r = row()
        add(ctk.CTkButton(r, text="Apply EQ", width=110, command=self._apply_para))
        add(ctk.CTkButton(r, text="Reset", width=90, command=lambda: self._reset_para()))

        add(ctk.CTkLabel(row(), text="Headphone library (AutoEq, needs internet)"))
        r = row()
        self.search = add(ctk.CTkEntry(r, width=300, placeholder_text="Headphone model"))
        add(ctk.CTkButton(r, text="Search", width=90, command=self._search_headphones))
        self.results = ctk.CTkOptionMenu(row(), values=["No results yet"], width=400, command=self._load_headphone)
        self.results.pack(side="left")
        self.studio_status = add(ctk.CTkLabel(row(), text="", wraplength=440))

    def _pick_device(self, name):
        try:
            AudioUtilities.SetDefaultDevice(self.devices[name])
            self.studio_status.configure(text="Output changed. Run Setup if this device has no processing.")
        except Exception:
            self.studio_status.configure(text="Could not switch here. Opening Windows sound settings.")
            os.startfile("ms-settings:sound")

    def _toggle_night(self):
        self.x["night"] = bool(self.night_switch.get())
        self._save_json(self.x_path, self.x)
        self._apply_apo_dsp()

    def _apply_para(self):
        try:
            bands = []
            for menu, (f, g, q) in self.para_rows:
                bands.append([menu.get(), max(20.0, min(20000.0, float(f.get()))),
                              max(-12.0, min(12.0, float(g.get()))), max(0.1, min(10.0, float(q.get())))])
        except ValueError:
            self.studio_status.configure(text="Frequency, gain and Q must be numbers.")
            return
        self.x["para"] = bands
        self._save_json(self.x_path, self.x)
        self._curve_state = None
        self._apply_apo_dsp()
        self.studio_status.configure(text="Parametric EQ applied.")

    def _reset_para(self):
        for _, entries in self.para_rows:
            entries[1].delete(0, "end")
            entries[1].insert(0, "0")
        self._apply_para()

    def _apply_apo_dsp(self):
        super()._apply_apo_dsp()
        if self.is_bypassed or not os.path.isdir(self.apo_dir):
            return
        bands = [b for b in self.x.get("para", []) if b[2]]
        lines = [f"Filter: ON {t} Fc {f:g} Hz Gain {g:g} dB Q {q:g}" for t, f, g, q in bands]
        if self.x.get("night"):
            lines += ["Filter: ON LSC Fc 120 Hz Gain -8 dB Q 0.7", "Filter: ON PK Fc 2500 Hz Gain 3 dB Q 0.9"]
        if not lines:
            return
        boost = max([0.0] + [b[2] for b in bands])
        if boost:
            lines.insert(0, f"Preamp: {-boost:g} dB")
        try:
            with open(self.apo_config_path, "a", encoding="ascii", errors="ignore") as f:
                f.write("\n".join(["Channel: all"] + lines) + "\n")
            self._trigger_apo_reload()
        except OSError as e:
            self.studio_status.configure(text=f"Could not write to Equalizer APO: {e}")

    def _fetch(self, url, done):
        self.studio_status.configure(text="Downloading...")

        def worker():
            try:
                with urllib.request.urlopen(url, timeout=15) as r:
                    text = r.read().decode("utf-8", "ignore")
            except Exception:
                text = None
            self._downloads.append((done, text))

        self._downloads = getattr(self, "_downloads", [])
        threading.Thread(target=worker, daemon=True).start()

    def _search_headphones(self):
        term = self.search.get().strip().lower()
        if len(term) < 2:
            return

        def done(text):
            found = re.findall(r"^- \[(.+?)\]\(\./(.+?)\)(?: by (.+))?$", text, re.M)
            self.matches = {f"{n} ({src.strip()})": (n, p) for n, p, src in found if term in n.lower()}
            names = list(self.matches)[:40]
            self.results.configure(values=names or ["No matches"])
            self.results.set("Choose a model" if names else "No matches")
            self.studio_status.configure(text=f"{len(self.matches)} matches.")

        self._fetch(self.AUTOEQ + "INDEX.md", done)

    def _load_headphone(self, label):
        if label not in getattr(self, "matches", {}):
            return
        name, path = self.matches[label]

        def done(text):
            keep = [ln.strip() for ln in text.splitlines()
                    if ln.startswith("Filter") or (ln.startswith("Preamp:") and "-" in ln)]
            if not keep:
                self.studio_status.configure(text="No filters in that profile.")
                return
            self._set_correction(keep)
            self.studio_status.configure(text=f"Correction on: {name}. Remove it from the Tools tab.")

        self._fetch(f"{self.AUTOEQ}{path}/{urllib.parse.quote(name)}%20ParametricEQ.txt", done)

    def _tick(self):
        while getattr(self, "_downloads", []):
            done, text = self._downloads.pop(0)
            if text is None:
                self.studio_status.configure(text="Download failed. Check your connection.")
            else:
                done(text)
        super()._tick()

    def _response(self, kind, f0, gain, q, z):
        a = 10 ** (gain / 40)
        w = 2 * math.pi * f0 / 48000
        c, al = math.cos(w), math.sin(w) / (2 * q)
        if kind == "PK":
            b = (1 + al * a, -2 * c, 1 - al * a)
            d = (1 + al / a, -2 * c, 1 - al / a)
        else:
            s = 1 if kind == "LSC" else -1
            r, p, m = 2 * math.sqrt(a) * al, a + 1, a - 1
            b = (a * (p - s * m * c + r), s * 2 * a * (m - s * p * c), a * (p - s * m * c - r))
            d = (p + s * m * c + r, -s * 2 * (m + s * p * c), p + s * m * c - r)
        return 20 * math.log10(abs((b[0] + b[1] * z + b[2] * z * z) / (d[0] + d[1] * z + d[2] * z * z)))

    def _draw_curve(self):
        c = self.curve
        w, h = c.winfo_width(), c.winfo_height()
        bands = [("PK", f, self.eq_gains[f], EQ_Q_FACTOR) for f in self.eq_freqs] + [tuple(b) for b in self.x.get("para", [])]
        if (w, h, bands) == self._curve_state or w < 50:
            return
        self._curve_state = (w, h, bands)
        c.delete("all")
        y = lambda db: h / 2 - db * (h / 2 - 16) / 18
        for db in (-12, -6, 0, 6, 12):
            c.create_line(34, y(db), w - 12, y(db), fill="#262c30")
            c.create_text(28, y(db), text=f"{db:+d}", anchor="e", fill="#7d868c")
        for freq, text in ((50, "50"), (200, "200"), (1000, "1k"), (5000, "5k"), (15000, "15k")):
            x = self._curve_x(freq, w)
            c.create_line(x, 8, x, h - 18, fill="#262c30")
            c.create_text(x, h - 9, text=text, fill="#7d868c")
        points = []
        for i in range(121):
            z = cmath.exp(-2j * math.pi * 20 * 1000 ** (i / 120) / 48000)
            total = sum(self._response(*band, z) for band in bands)
            points += [self._curve_x(20 * 1000 ** (i / 120), w), y(max(-18, min(18, total)))]
        c.create_polygon(points[0], y(0), *points, points[-2], y(0), fill="#103a40", outline="")
        c.create_line(*points, fill="#0f7c8c", width=6)
        c.create_line(*points, fill="#5ff0ff", width=2)
        for f0 in self.eq_freqs:
            px, py = self._curve_x(f0, w), y(self.eq_gains[f0])
            c.create_oval(px - 5, py - 5, px + 5, py + 5, fill="#111416", outline="#5ff0ff", width=2)

    def _drag_curve(self, e):
        w, h = self.curve.winfo_width(), self.curve.winfo_height()
        f0 = min(self.eq_freqs, key=lambda f: abs(self._curve_x(f, w) - e.x))
        gain = round(max(-12, min(12, (h / 2 - e.y) * 18 / (h / 2 - 16))) * 2) / 2
        self.eq_sliders[f0].set(gain)
        self.on_eq_band_change(f0, gain)


class App139(App138):
    """1.3.9: Footsteps mode, and a full return to pre-launch sound settings on exit."""
    footsteps_on = False
    FOOT_EQ = [-8, -7, -5, -3, 0, 2, 5, 7, 6, 3]

    def __init__(self, *args, **kwargs):
        self._seen, self._original_device, self._switched = {}, None, False
        self._before_foot = None
        super().__init__(*args, **kwargs)

    def _init_audio_endpoint(self):
        volume, name, status = super()._init_audio_endpoint()
        if volume and name not in self._seen:
            try:
                self._seen[name] = (volume, volume.GetMasterVolumeLevelScalar(), volume.GetMute())
            except Exception:
                pass
        return volume, name, status

    def _build_ui(self):
        self.session_path = os.path.join(self.base_dir, "session.json")
        old = self._load_json(self.session_path, {})
        if old.get("device") == self.current_device_name:
            self.initial_sys_vol, self.initial_mute_state = old["volume"], old["mute"]
            if self.current_device_name in self._seen:
                vol = self._seen[self.current_device_name][0]
                self._seen[self.current_device_name] = (vol, old["volume"] / 100, old["mute"])
        self._save_json(self.session_path, {"device": self.current_device_name,
                        "volume": self.initial_sys_vol, "mute": self.initial_mute_state})
        entry = self.__dict__.get("device_defaults", {})
        for name in [n for n, e in entry.items() if e.get("preset_name") == "FPS Footsteps"]:
            del entry[name]
        super()._build_ui()
        self.foot_btn = ctk.CTkButton(self.ab_btn.master, text="Footsteps: off", width=130, height=28,
                                      fg_color="#33373b", command=lambda: self.set_footsteps(not self.footsteps_on))
        self.foot_btn.pack(side="right", padx=8)
        tab = self.tabview.tab("Studio")
        self.x.setdefault("foot", 100)
        self.foot_label = ctk.CTkLabel(tab, text=f"Footsteps strength: {self.x['foot']}%  (Ctrl+Alt+F)")
        self.foot_label.pack(anchor="w", padx=12)
        fader = Fader(tab, 50, 150, command=self._set_strength)
        fader.pack(fill="x", padx=12)
        fader.set(self.x["foot"])

    def _footstep_settings(self):
        k = self.x["foot"] / 100
        return {"boost_vol": self.boost_vol, "bass_boost": 0, "stereo_width": 120, "crossfeed": 0,
                "distance": 0, "elevation": 0, "center_focus": 0, "room_mode": "None", "room_intensity": 100,
                "eq_gains": [max(-12, min(12, round(g * k * 2) / 2)) for g in self.FOOT_EQ]}

    def set_footsteps(self, on):
        if on == self.footsteps_on:
            return
        if on:
            self._before_foot = (self.current_preset_name, self._capture_current_settings())
            self.footsteps_on = True
            self._apply_settings_dict(self._footstep_settings(), "FPS Footsteps")
        else:
            name, settings = self._before_foot
            settings["boost_vol"] = self.boost_vol
            self._apply_settings_dict(settings, name)
            self.footsteps_on = False
            self.preset_dropdown.set(name)
        self._apply_apo_dsp()
        self.foot_btn.configure(text=f"Footsteps: {'on' if on else 'off'}",
                                fg_color="#0f7c8c" if on else "#33373b")

    def _set_strength(self, value):
        self.x["foot"] = int(value)
        self.foot_label.configure(text=f"Footsteps strength: {int(value)}%  (Ctrl+Alt+F)")
        self._save_json(self.x_path, self.x)
        if self.footsteps_on:
            self._apply_settings_dict(self._footstep_settings(), "FPS Footsteps")

    def on_select_preset(self, preset_name, save_to_device=True):
        if preset_name == "FPS Footsteps":
            self.set_footsteps(True)
            return
        if self.footsteps_on:
            self.footsteps_on = False
            self.foot_btn.configure(text="Footsteps: off", fg_color="#33373b")
        super().on_select_preset(preset_name, save_to_device)

    def _load_default_for_device(self, dev_name):
        if self.footsteps_on:
            self.set_footsteps(False)
        super()._load_default_for_device(dev_name)

    def _save_device_default_state(self):
        if not self.footsteps_on:
            super()._save_device_default_state()

    def _handle_key(self, key):
        if key == 5:
            self.set_footsteps(not self.footsteps_on)
        else:
            super()._handle_key(key)

    def _pick_device(self, name):
        if not self._switched:
            try:
                self._original_device = AudioUtilities.GetSpeakers().id
            except Exception:
                self._original_device = None
            self._switched = True
        super()._pick_device(name)

    def _restore_baseline_audio_on_exit(self):
        if self._cleaned_up_on_exit:
            return
        self.footsteps_on = False
        super()._restore_baseline_audio_on_exit()
        for volume, level, mute in self._seen.values():
            try:
                volume.SetMasterVolumeLevelScalar(max(0.0, min(1.0, level)), None)
                volume.SetMute(int(mute), None)
            except Exception:
                pass
        if self._original_device:
            try:
                AudioUtilities.SetDefaultDevice(self._original_device)
            except Exception:
                pass
        try:
            os.remove(self.session_path)
        except OSError:
            pass


class App140(App139):
    """1.4.0: Footsteps is a light layer over your own sound, not a replacement for it."""
    FOOT_BANDS = (("LSC", 80, -3.0, 0.7), ("PK", 220, 2.0, 1.4), ("PK", 2800, 4.0, 1.4), ("PK", 5500, 2.5, 1.8))

    def set_footsteps(self, on):
        if on == self.footsteps_on:
            return
        self.footsteps_on = on
        self.foot_btn.configure(text=f"Footsteps: {'on' if on else 'off'}",
                                fg_color="#0f7c8c" if on else "#33373b")
        self._apply_apo_dsp()

    def _set_strength(self, value):
        self.x["foot"] = int(value)
        self.foot_label.configure(text=f"Footsteps strength: {int(value)}%  (Ctrl+Alt+F)")
        self._save_json(self.x_path, self.x)
        if self.footsteps_on:
            self._schedule_apo_dsp()

    def _save_device_default_state(self):
        App138._save_device_default_state(self)

    def _apply_apo_dsp(self):
        super()._apply_apo_dsp()
        if not self.footsteps_on or self.is_bypassed or not os.path.isdir(self.apo_dir):
            return
        k = self.x["foot"] / 100
        lines = ["Channel: all", f"Preamp: {-2.5 * k:.1f} dB"]
        lines += [f"Filter: ON {t} Fc {f} Hz Gain {g * k:.1f} dB Q {q}" for t, f, g, q in self.FOOT_BANDS]
        try:
            with open(self.apo_config_path, "a", encoding="ascii", errors="ignore") as f:
                f.write("\n".join(lines) + "\n")
            self._trigger_apo_reload()
        except OSError as e:
            self.studio_status.configure(text=f"Could not write to Equalizer APO: {e}")


class App141(App140):
    """1.4.1: live spectrum bars driven by what is playing."""
    BARS = 32

    def _build_ui(self):
        super()._build_ui()
        self.spec = ctk.CTkCanvas(self.curve.master, height=130, bg="#111416", highlightthickness=0)
        self.spec.pack(fill="x", pady=(10, 0), before=self.curve)
        self._levels, self._shown, self._peaks = [0.0] * self.BARS, [0.0] * self.BARS, [0.0] * self.BARS
        self._spec_error = None
        threading.Thread(target=self._capture, daemon=True).start()
        self.after(500, self._animate)

    def _capture(self):
        try:
            comtypes.CoInitialize()
            import numpy as np
            import soundcard as sc
        except Exception:
            self._spec_error = "Spectrum needs: pip install --upgrade soundcard numpy"
            return
        rate, size = 48000, 2048
        window = np.hanning(size)
        edges = np.geomspace(40, 16000, self.BARS + 1) * size / rate
        ring = np.zeros(size)
        while True:
            try:
                device = self.current_device_name
                speaker = sc.default_speaker()
                mic = sc.get_microphone(speaker.id, include_loopback=True)
                with mic.recorder(samplerate=rate, blocksize=1024) as recorder:
                    while device == self.current_device_name:
                        chunk = recorder.record(numframes=1024).mean(axis=1)
                        ring = np.concatenate((ring[len(chunk):], chunk))[-size:]
                        power = np.abs(np.fft.rfft(ring * window)) / (size / 4)
                        levels = []
                        for lo, hi in zip(edges[:-1], edges[1:]):
                            a = int(lo)
                            peak = power[a:max(a + 1, int(hi))].max()
                            levels.append(float(np.clip((20 * np.log10(peak + 1e-9) + 66) / 60, 0, 1)))
                        self._levels, self._spec_error = levels, None
            except Exception as e:
                self._spec_error = f"Spectrum unavailable: {e}"[:70]
                time.sleep(2)

    def _animate(self):
        delay = 250
        if self.winfo_viewable():
            delay = 33
            c = self.spec
            w, h = c.winfo_width(), c.winfo_height()
            c.delete("all")
            if self._spec_error:
                c.create_text(w / 2, h / 2, text=self._spec_error, fill="#9a9fa3", width=w - 20)
            else:
                step = (w - 16) / self.BARS
                for i, level in enumerate(self._levels):
                    self._shown[i] = max(level, self._shown[i] - 0.05)
                    self._peaks[i] = max(self._shown[i], self._peaks[i] - 0.012)
                    x = 8 + i * step
                    for seg in range(int(self._shown[i] * 18)):
                        y = h - 8 - seg * (h - 16) / 18
                        color = "#ff5a3c" if seg > 15 else "#e0a83c" if seg > 11 else "#3fd8e8"
                        c.create_rectangle(x, y - (h - 16) / 18 + 2, x + step - 3, y, fill=color, width=0)
                    top = h - 8 - self._peaks[i] * (h - 16)
                    c.create_rectangle(x, top - 2, x + step - 3, top, fill="#f1f2ef", width=0)
        self.after(delay, self._animate)


class App142(App141):
    """1.4.2: double-click or right-click resets a control; one button resets all."""
    SLIDERS = (("boost_slider", "boost_vol", 100), ("bass_slider", "bass_boost", 0),
               ("width_slider", "stereo_width", 100), ("crossfeed_slider", "crossfeed", 0),
               ("distance_slider", "distance", 0), ("elevation_slider", "elevation", 0),
               ("center_slider", "center_focus", 0), ("env_intensity_slider", "room_intensity", 100))

    def _build_ui(self):
        super()._build_ui()
        for attr, key, fallback in self.SLIDERS:
            self._bind_reset(getattr(self, attr), lambda k=key, d=fallback: self._start_values().get(k, d))
        for i, freq in enumerate(self.eq_freqs):
            self._bind_reset(self.eq_sliders[freq], lambda i=i: self._start_values().get("eq_gains", [0] * 10)[i])
        defaults = {(100, 300): 200, (-100, 100): 0, (50, 150): 100}
        for name in ("Tools", "Studio"):
            for w in self.tabview.tab(name).winfo_children():
                if isinstance(w, Fader):
                    self._bind_reset(w, lambda v=defaults[(w.lo, w.hi)]: v)
        for event in ("<Double-Button-1>", "<Button-3>"):
            self.curve.bind(event, self._reset_point)
        ctk.CTkButton(self.ab_btn.master, text="Reset to preset", width=130, height=28,
                      fg_color="#33373b", command=self._reset_all).pack(side="right", padx=(0, 0))

    def _start_values(self):
        return self.presets.get(self.current_preset_name, {})

    def _bind_reset(self, fader, value):
        for event in ("<Double-Button-1>", "<Button-3>"):
            fader.bind(event, lambda _e: fader._user(value()))

    def _reset_point(self, e):
        w = self.curve.winfo_width()
        i = min(range(10), key=lambda i: abs(self._curve_x(self.eq_freqs[i], w) - e.x))
        freq = self.eq_freqs[i]
        gain = self._start_values().get("eq_gains", [0] * 10)[i]
        self.eq_sliders[freq].set(gain)
        self.on_eq_band_change(freq, gain)

    def _reset_all(self):
        start = self._start_values()
        if not start:
            self.status_label.configure(text="No saved preset to return to. Pick one from the list.")
            return
        self._apply_settings_dict(dict(start), self.current_preset_name)
        self._apply_apo_dsp()


class App143(App142):
    """1.4.3: one gain stage for the whole chain, plus live Bass/Night/Footsteps curve."""
    LIMITER = r"C:\Program Files\EqualizerAPO\VSTPlugins\LoudMax64.dll"
    LIMITER_DRIVE_DB = 4.0  # Gives bass/EQ headroom without killing volume

    def _build_ui(self):
        super()._build_ui()
        self.x.setdefault("auto_clip_adjust", True)
        self._last_auto_drop = 0.0
        self.auto_clip_switch = ctk.CTkSwitch(
            self.tabview.tab("Tools"),
            text="Auto-reduce boost on CLIP alert",
            command=self._toggle_auto_clip_adjust,
        )
        self.auto_clip_switch.pack(anchor="w", padx=12, pady=4)
        if self.x["auto_clip_adjust"]:
            self.auto_clip_switch.select()

    def _toggle_auto_clip_adjust(self):
        self.x["auto_clip_adjust"] = bool(self.auto_clip_switch.get())
        self._save_json(self.x_path, self.x)
        state = "on" if self.x["auto_clip_adjust"] else "off"
        self.x_status.configure(text=f"Auto clip adjust {state}.")

    def _tick(self):
        super()._tick()
        peak = self._peak()
        if (
            self.x.get("auto_clip_adjust")
            and not self.is_bypassed
            and self.boost_vol > 100
            and peak is not None
            and peak >= 0.99
            and time.time() - self._last_auto_drop >= 1.0
        ):
            self._last_auto_drop = time.time()
            new_boost = max(100, self.boost_vol - 5)
            self._set_volume_tandem(
                sys_pct=self.sys_vol,
                boost_pct=new_boost,
                write_windows_vol=False,
                update_sliders=True,
                trigger_dsp=True,
                immediate_dsp=True,
            )
            self.status_label.configure(
                text=f"Auto-reduced boost to {new_boost}% to stop clipping",
                text_color="#945d00",
            )

    def _apply_apo_dsp(self):
        if not os.path.isdir(self.apo_dir):
            return
        # Let every older layer write to a scratch file, then write directly to apo_live.txt.
        live = self.apo_config_path
        staging = os.path.join(self.base_dir, "apo_staging.txt")
        try:
            if os.path.exists(staging):
                os.remove(staging)
            self.apo_config_path = staging
            try:
                super()._apply_apo_dsp()
            finally:
                self.apo_config_path = live
            with open(staging, encoding="ascii", errors="ignore") as f:
                lines = f.read().splitlines()
            note = None
            if self.anti_clip_enabled and not self.is_bypassed:
                lines, note = self._protect(lines)
            with open(live, "w", encoding="ascii", errors="ignore") as f:
                f.write("\n".join(lines) + "\n")
                f.flush()
            self._trigger_apo_reload()
            if note:
                self.status_label.configure(text=note, text_color="#2f6690")
        except OSError as e:
            self.status_label.configure(text=f"Could not write DSP config: {e}"[:70], text_color="#945d00")

    def _protect(self, lines):
        """Replaces all global preamps with a single one based on the whole chain's peak."""
        peak_db = self._chain_peak_db(lines)
        boost_db = 26.0 * (max(0.0, (self.boost_vol - 100) / 200.0) ** 0.85)
        limiter = os.path.exists(self.LIMITER)
        if limiter:
            raw_preamp = boost_db - max(0.0, peak_db - self.LIMITER_DRIVE_DB)
            # Never make the audio QUIETER than unboosted when Boost > 100%
            preamp = max(0.0, raw_preamp) if self.boost_vol > 100 else raw_preamp
        else:
            # No limiter: still allow safe positive boost up to 0 dB floor on boosted presets
            raw_preamp = min(boost_db, -(peak_db + 0.5) if peak_db > 0.01 else -peak_db)
            preamp = max(0.0, raw_preamp) if self.boost_vol > 100 else raw_preamp

        kept, channel = [], "all"
        for line in lines:
            if line.startswith("Channel:"):
                channel = line.split(":", 1)[1].strip()
            if line.startswith("Preamp:") and channel == "all":
                continue
            kept.append(line)
        out = ["Channel: all", f"Preamp: {preamp:.2f} dB"] + kept
        if limiter:
            out += ["Channel: all", f'VSTPlugin: Library "{self.LIMITER}"', "Preamp: -1.0 dB"]
            return out, f"Protected by limiter (preamp {preamp:+.1f} dB)"
        return out, f"No limiter: preamp {preamp:+.1f} dB, boost limited"

    def _chain_peak_db(self, lines):
        """Worst-case sine level at either output, following mixes, delays and filters."""
        freqs = [20 * 1000 ** (i / 599) for i in range(600)]
        freqs += [float(m) for line in lines for m in re.findall(r"Fc ([\d.]+)", line)]
        peak = 1e-9
        for freq in freqs:
            z = cmath.exp(-2j * math.pi * freq / 48000)
            rows = [[1 + 0j, 0j], [0j, 1 + 0j]]
            targets, channel = (0, 1), "all"
            for line in lines:
                key, _, value = line.partition(":")
                gain = 1
                if key == "Channel":
                    channel = value.strip()
                    targets = {"L": (0,), "R": (1,)}.get(channel, (0, 1))
                    continue
                if key == "Copy":
                    new = [list(rows[0]), list(rows[1])]
                    for out, expr in re.findall(r"([LR])=(\S+)", value):
                        terms = re.findall(r"(-?[\d.]+)\*([LR])", expr)
                        new["LR".index(out)] = [
                            sum(float(c) * rows["LR".index(s)][n] for c, s in terms) for n in (0, 1)]
                    rows = new
                    continue
                if key == "Delay":
                    gain = cmath.exp(-2j * math.pi * freq * float(value.split()[0]) / 1000)
                elif key == "Preamp" and channel != "all":
                    gain = 10 ** (float(value.split()[0]) / 20)
                elif key.startswith("Filter"):
                    gain = self._filter_gain(value, z)
                elif key == "GraphicEQ":
                    gain = self._graphic_gain(value, freq)
                else:
                    continue
                for r in targets:
                    rows[r] = [v * gain for v in rows[r]]
            peak = max(peak, *(abs(a) + abs(b) for a, b in rows))
        return 20 * math.log10(peak)

    @staticmethod
    def _filter_gain(text, z):
        def number(pattern, default):
            found = re.search(pattern, text)
            return float(found.group(1)) if found else default

        words = text.split()
        if not words or words[0] != "ON":
            return 1
        kind, f0 = words[1], number(r"Fc\s+([\d.]+)", 1000.0)
        gain, q = number(r"Gain\s+(-?[\d.]+)", 0.0), number(r"Q\s+([\d.]+)", 0.707)
        a = 10 ** (gain / 40)
        w = 2 * math.pi * min(f0, 23000) / 48000
        c, al = math.cos(w), math.sin(w) / (2 * q)
        if kind in ("PK", "PEQ"):
            b, d = (1 + al * a, -2 * c, 1 - al * a), (1 + al / a, -2 * c, 1 - al / a)
        elif kind in ("LP", "LPQ", "HP", "HPQ"):
            s = 1 if kind.startswith("LP") else -1
            b, d = ((1 - s * c) / 2, s * (1 - s * c), (1 - s * c) / 2), (1 + al, -2 * c, 1 - al)
        elif kind in ("LS", "LSC", "HS", "HSC"):
            s = 1 if kind.startswith("LS") else -1
            r, p, m = 2 * math.sqrt(a) * al, a + 1, a - 1
            b = (a * (p - s * m * c + r), s * 2 * a * (m - s * p * c), a * (p - s * m * c - r))
            d = (p + s * m * c + r, -s * 2 * (m + s * p * c), p + s * m * c - r)
        else:
            return 10 ** (max(gain, 0.0) / 20)
        return (b[0] + b[1] * z + b[2] * z * z) / (d[0] + d[1] * z + d[2] * z * z)

    @staticmethod
    def _graphic_gain(text, freq):
        pts = [tuple(map(float, p.split())) for p in text.split(";") if len(p.split()) == 2]
        if not pts:
            return 1
        db = pts[0][1] if freq <= pts[0][0] else pts[-1][1]
        for (f1, g1), (f2, g2) in zip(pts, pts[1:]):
            if f1 < freq <= f2:
                db = g1 + (g2 - g1) * math.log(freq / f1) / math.log(f2 / f1)
        return 10 ** (db / 20)

    def on_bass_change(self, value):
        super().on_bass_change(value)
        self._curve_state = None
        if hasattr(self, "curve"):
            self._draw_curve()

    def _draw_curve(self):
        c = self.curve
        w, h = c.winfo_width(), c.winfo_height()

        q_10band = globals().get("EQ_Q_FACTOR", 1.41)
        bands = [("PK", f, self.eq_gains[f], q_10band) for f in self.eq_freqs] + [
            tuple(b) for b in self.x.get("para", [])
        ]

        if self.bass_boost > 0:
            bass_ratio = self.bass_boost / 100.0
            bands += [
                ("LSC", 90, 14.0 * bass_ratio, 0.70),
                ("PK", 55, 5.5 * bass_ratio, 1.10),
                ("PK", 115, 3.5 * bass_ratio, 1.00),
            ]

        night_on = bool(self.x.get("night"))
        if night_on:
            bands += [
                ("LSC", 120, -8.0, 0.7),
                ("PK", 2500, 3.0, 0.9),
            ]

        foot_on = bool(getattr(self, "footsteps_on", False))
        foot_strength = self.x.get("foot", 100) if foot_on else 0
        if foot_on and hasattr(self, "FOOT_BANDS"):
            k = foot_strength / 100.0
            bands += [(t, f, g * k, q) for t, f, g, q in self.FOOT_BANDS]

        state = (w, h, tuple(bands), self.bass_boost, night_on, foot_on, foot_strength)
        if state == self._curve_state or w < 50:
            return
        self._curve_state = state

        c.delete("all")
        y = lambda db: h / 2 - db * (h / 2 - 16) / 18
        for db in (-12, -6, 0, 6, 12):
            c.create_line(34, y(db), w - 12, y(db), fill="#262c30")
            c.create_text(28, y(db), text=f"{db:+d}", anchor="e", fill="#7d868c")
        for freq, text in ((50, "50"), (200, "200"), (1000, "1k"), (5000, "5k"), (15000, "15k")):
            x = self._curve_x(freq, w)
            c.create_line(x, 8, x, h - 18, fill="#262c30")
            c.create_text(x, h - 9, text=text, fill="#7d868c")

        points = []
        for i in range(121):
            z = cmath.exp(-2j * math.pi * 20 * 1000 ** (i / 120) / 48000)
            total = sum(self._response(*band, z) for band in bands)
            points += [self._curve_x(20 * 1000 ** (i / 120), w), y(max(-18, min(18, total)))]
        c.create_polygon(points[0], y(0), *points, points[-2], y(0), fill="#103a40", outline="")
        c.create_line(*points, fill="#0f7c8c", width=6)
        c.create_line(*points, fill="#5ff0ff", width=2)
        for f0 in self.eq_freqs:
            px, py = self._curve_x(f0, w), y(self.eq_gains[f0])
            c.create_oval(px - 5, py - 5, px + 5, py + 5, fill="#111416", outline="#5ff0ff", width=2)


if __name__ == "__main__":
    mutex_handle = acquire_single_instance_mutex()
    if mutex_handle is None:
        bring_existing_instance_to_front()
        sys.exit(0)

    start_minimized = "--minimized" in sys.argv
    app = App143(start_minimized=start_minimized)
    app.mainloop()