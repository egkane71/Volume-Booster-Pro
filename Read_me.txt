# Volume Booster Pro (v1.3.4) — User & Operations Manual

**Author:** E.G.Kane | **Release:** 2026 | **Engine:** Equalizer APO Live DSP + Windows WASAPI

Markdown
> ⚠️ **HEARING & HARDWARE SAFETY WARNING**
> This software can amplify audio output up to **300% (+26 dB preamp)** and apply heavy low-frequency boosts. Prolonged exposure to high sound pressure levels can cause **permanent hearing damage or tinnitus**, and extreme gain may damage headphones, speakers, or audio amplifiers.
>
> **Use at your own risk.** Always start at low volume levels, increase gain gradually, and keep **Smart Anti-Clipping Headroom Protection** enabled. By downloading, installing, or running this software, you assume full responsibility for your hearing and audio hardware. Provided "AS IS" without warranty or liability under the MIT License.

---

## 1. Overview & Architecture

**Volume Booster Pro** is a real-time Windows audio processor and spatial DSP controller. Rather than simply clipping digital audio inside a single player, it operates in tandem with the Windows Master Volume endpoint (`pycaw`) and **Equalizer APO** (`C:\Program Files\EqualizerAPO\config\apo_live.txt`) to deliver system-wide gain, sub-bass enhancement, 3D spatial positioning, acoustic environment simulation, and a 10-band parametric equalizer.

### Key Operational Safeguards

* **Single-Instance Mutex Protection:** Launching the app while it is already open (or minimized in the system tray) brings the existing window to the foreground instead of spawning duplicate DSP controllers.
* **True-Identity A/B Bypass:** Toggling **A/B: RAW BYPASS** writes an explicit identity passthrough (`Preamp: 0.0 dB`, `Copy: L=1.0*L+0.0*R R=1.0*R+0.0*L`, `Delay: 0.0 ms`) so you can compare processed vs. untouched audio instantaneously.
* **Clean Exit Audio Restoration:** Selecting **Exit Completely** from the system tray restores your exact pre-launch Windows System Volume and Mute state while resetting Equalizer APO back to 100% neutral passthrough.
* **Persistent AppData Storage:** All user presets, per-device defaults, and per-app profile rules are stored in `%APPDATA%\VolumeBoosterPro\` so future installer upgrades never overwrite your custom configurations.

---

## 2. Initial Setup & Equalizer APO Linking

1. **Run the Installer (`VolumeBoosterPro_Setup_v1.3.4.exe`):**
* Automatically terminates any running instance, upgrades prior installations cleanly, verifies Equalizer APO is installed (installing via `winget` if absent), and links `config.txt` to `apo_live.txt`.


2. **Verify Audio Device Binding (`⚙ APO` Button):**
* Click **⚙ APO** in the top-right header bar to launch Equalizer APO's **Device Selector** with administrator privileges.
* Ensure the checkbox next to your active playback device (e.g., *Speakers*, *Poly BT700*, or *USB Audio Device*) is checked. If you make a new selection, reboot or restart the `Audiosrv` Windows service once to activate the APO hook.


3. **Confirm Active Output:**
* Check the cyan banner above the circular gauge (`🔊 Active Output: <Device Name>`). When you switch headphones, speakers, or Bluetooth dongles in Windows, the app automatically detects the change and loads that device's saved profile.



---

## 3. Top Header Bar & Live Telemetry Gauge

### Header Controls

| Control | Function |
| --- | --- |
| **`🗕 Tray` / Window `X**` | Minimizes the interface to the Windows System Tray while keeping live DSP running in the background. |
| **`⚙ APO`** | Opens Equalizer APO's Device Selector / Configurator (or offers automatic `winget` installation if missing). |
| **`A/B: PROCESSED` / `RAW BYPASS**` | Instant toggle between your active DSP chain (green) and 100% neutral passthrough (gray) for real-time listening comparisons. |

### Multi-Ring Circular Gauge

* **Outer Ring (Output Level `0% – 300%`):** Blue (`1%–100%` standard Windows volume), Amber (`101%–200%` boosted preamp), Red (`>200%` high-output boost or `MUTED`), Gray (`BYPASS`).
* **Inner Ring (Sub-Bass `0% – 150%`):** Purple (`1%–100%`) shifting to Magenta (`>100% SLAM`) when low-end boost is active.
* **Outer Halo Ring (Spatial Width):** Cyan perimeter ring illuminates whenever Stereo Width exceeds `100%`.

---

## 4. Preset Management & Per-Device Profiles

Located directly beneath the status bar:

* **Preset Dropdown:** Switch between built-in starter profiles (*Default Flat*, *Poly BT700 Music*, *Desktop Speakers Rich*, *Late Night Cinema*, *FPS Footsteps*) and your custom saved presets.
* **`+ Save` Button:** Saves all current sliders, spatial settings, acoustic environment, and 10-band EQ curves under a custom name—and automatically assigns that preset as the default whenever your current playback device is connected.
* **`🗑` (Delete) Button:** Deletes custom user presets (built-in starter presets are protected from deletion).

---

## 5. Tab-by-Tab Process Guide

### Tab 1: Gain & Spatial 3D

1. **Tandem Volume & Booster Engine:**
* **System Volume (`0% – 100%`):** Controls the native Windows Master Volume. Lowering System Volume below `100%` automatically resets Volume Booster to `100%` to prevent gain-staging distortion.
* **Volume Booster (`100% – 300%`):** Pushing above `100%` automatically raises Windows System Volume to `100%` (remembering your prior volume) and applies up to `+26.0 dB` of curved preamp gain plus mid-range presence lift (`1.2 kHz` and `3.5 kHz`). Returning Volume Booster to `100%` restores your pre-boost System Volume.
* **Sub-Bass & Punch Booster (`0% – 150%`):** Stacks a `90 Hz` low-shelf boost (up to `+21.0 dB` at `150% SLAM`) with targeted `55 Hz` sub-thump and `115 Hz` kick-punch peaking filters.
* **Quick Preset Row:** One-click buttons for **Mute**, **50%**, **100%**, **150%**, **200%**, and **MAX (`300%`)**.


2. **Spatial Audio Engine:**
* **Stereo Width (`0% – 200%`):** Adjusts Mid/Side channel matrixing (`0%` = mono, `100%` = natural stereo, `200%` = wide 3D soundstage).
* **Headphone Crossfeed (`0% – 100%`):** Blends a controlled fraction of opposite-channel audio into each ear to reduce headphone fatigue and create a natural speaker-like center image.
* **Virtual Distance (`0% – 100%`):** Applies a smooth `4.5 kHz` high-shelf air absorption roll-off to push sound sources farther away.
* **Height / Elevation (`0% – 100%`):** Uses HRTF spectral cues (`-1.6 kHz` notch + `+7.8 kHz` pinna shelf) to elevate the perceived vertical soundstage.
* **Center Dialogue Focus (`0% – 100%`):** Reinforces mono-summed center energy and boosts vocal intelligibility around `2.2 kHz`.


3. **Acoustic Environment Simulator:**
* Select from **9 modeled spaces**: *Car Cabin*, *Studio*, *Bathroom (Tile)*, *Hallway (Corridor)*, *Cinema*, *Concert Hall*, *Arena / Stadium*, *Cathedral*, and *Underwater*.
* **Environment Depth / Intensity (`0% – 200%`):** Dynamically scales inter-channel reflection delays, wet/dry matrix ratios, and room resonance filters (automatically disables when **None** is selected).



### Tab 2: 10-Band EQ

* **Quick Curve Buttons:** Instantly load **Flat**, **Bass Boost**, **Cinema**, **Gaming**, or **Vocal** curves.
* **10 Parametric Bands (`31 Hz` to `16 kHz`):** Fine-tune individual frequencies from `-12 dB` to `+12 dB` (`Q = 1.41`). Changes commit automatically after a 50 ms debounce and save to your active device profile.

### Tab 3: Smart & Protection

1. **Smart Anti-Clipping Headroom Protection:**
* When enabled, automatically trims preamp headroom (up to `-2.5 dB`) whenever heavy Sub-Bass (`>90%`) is stacked with high Volume Boost (`>180%`), preventing digital clipping while preserving low-end punch.


2. **Per-App Automatic Audio Profiles:**
* **Real-Time Peak Detection:** Monitors Windows WASAPI audio meters (`GetPeakValue() > 0.0001`) so silent background utilities (such as LED lighting controllers like `skydimo-core.exe`) are ignored and only apps actively outputting sound trigger profile switches.
* **Binding a Profile to an App:**
1. Select an executable from the left dropdown (click **`↻`** to refresh currently active audio sessions).
2. Select the target preset from the right dropdown and click **`+ Bind App`**.
3. Enable the **Per-App Automatic Audio Profiles** switch—whenever that app plays audio, Volume Booster Pro automatically switches to its bound preset without overwriting your hardware device's default profile.


* **Ignoring Non-Audio Apps (`🚫 Ignore App`):** Adds a selected process to your permanent ignore list (`app_profiles.json`) and removes any existing binding.
* **Removing a Rule (`🗑`):** Deletes the preset binding for the selected app.



### Tab 4: About

* Displays the active release version (`1.3.4`), application branding, author credit (**Coded by 'E.G.Kane' 2026**), and DSP architecture summary.

---

## 6. Windows System Tray & Now Playing Controls

* **System Tray Menu (Right-Click Tray Icon):**
* **Show Volume Booster Pro:** Restores and focuses the main window.
* **A/B Bypass (Raw Audio):** Toggles raw passthrough without opening the window.
* **Mute Audio:** Toggles system mute.
* **Presets Submenu:** Switch presets directly from the taskbar tray.
* **About:** Opens the window straight to the About tab.
* **Exit Completely:** Resets Equalizer APO to neutral passthrough, restores pre-launch Windows System Volume, and closes the application.


* **Now Playing Media Bar (Bottom Card):**
* Uses Windows Runtime (`WinRT`) Global System Media Transport Controls to display the active track title and artist across browsers, Spotify, and media players, with working **Previous (`⏮`)**, **Play/Pause (`⏯`)**, and **Next (`⏭`)** buttons.