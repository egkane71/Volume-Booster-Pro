<p align="center">
  <img src="app_icon.png" alt="Volume Booster Pro Logo" width="128" />
</p>

<h1 align="center">Volume Booster Pro (v1.3.9)</h1>

<p align="center">
  <strong>System-Wide Windows Volume Booster, Sub-Bass Enhancer, Parametric EQ, Live Spectrum &amp; 3D Spatial DSP Studio</strong><br/>
  Powered by Equalizer APO, Windows WASAPI &amp; Python (CustomTkinter) • Coded by <strong>E.G.Kane</strong> (2026)
</p>

---

> ⚠️ **HEARING & HARDWARE SAFETY WARNING**
> This software can amplify system audio up to **300% (+26 dB preamp)** and apply heavy low-frequency boosts. Prolonged exposure to high sound pressure levels can cause **permanent hearing damage or tinnitus**, and extreme gain may damage headphones, speakers, or audio amplifiers.
>
> **Use at your own risk.** Always start at low volume levels, increase gain gradually, and keep **Smart Anti-Clipping Headroom Protection** enabled. By downloading, installing, or running this software, you assume full responsibility for your hearing and audio hardware. Provided **"AS IS"** without warranty or liability under the [MIT License](LICENSE).

---

## Key Features

* **Tandem Volume & Booster Engine (`0% – 300%`):** Seamlessly bridges native Windows Master Volume (`0%–100%`) with curved Equalizer APO preamp gain (`100%–300%`, up to `+26.0 dB`), enforces a user-configurable safety cap (`200%` default), and restores your prior Windows volume when dialed back to `100%`.
* **Sub-Bass & Punch Booster (`0% – 150%`):** Stacks a `90 Hz` low-shelf boost with targeted `55 Hz` sub-thump and `115 Hz` kick-punch filters, reflected live on the frequency response curve.
* **3D Spatial Audio Engine:** Real-time Mid/Side **Stereo Width** (`0%–200%`), **Headphone Crossfeed**, **Virtual Distance** air roll-off, **HRTF Height/Elevation**, and **Center Dialogue Focus**.
* **16 Scalable Acoustic Environments:** *Living Room (Nearfield)*, *Car Cabin*, *Studio*, *Jazz Club*, *Bathroom (Tile)*, *Hallway (Corridor)*, *Parking Garage*, *Cinema*, *Drive-In Theater*, *Concert Hall*, *Open-Air Amphitheater*, *Arena / Stadium*, *Cathedral*, *Cave / Cavern*, *Vinyl / Vintage*, and *Underwater* with adjustable depth/intensity (`0%–200%`).
* **10-Band Graphic + 5-Band Parametric EQ:** Individual `-12 dB` to `+12 dB` graphic sliders (`31 Hz – 16 kHz`), draggable live response curve, one-click curves (*Flat*, *Bass Boost*, *Cinema*, *Gaming*, *Vocal*), and a 5-band parametric EQ (`PK`, `LSC`, `HSC`) with **Night Mode** and **Footsteps** overlay.
* **Live Spectrum Analyzer & Output Meter:** Real-time 32-band loopback FFT spectrum bars with peak hold, live dBFS level bar, and `CLIP` alert indicator.
* **AutoEq Headphone Library & Correction:** Search and apply headphone correction profiles directly from AutoEq or import/remove local Equalizer APO `.txt` filter files.
* **Smart Anti-Clipping & Auto-Clip Adjust:** Single-stage peak analysis with optional `LoudMax64.dll` VST limiter support (`LIMITER_DRIVE_DB = 4.0`), plus an **Auto-reduce boost on CLIP alert** toggle on the **Tools** tab that steps boost down automatically when clipping is detected.
* **Per-App Profiles, Hotkeys & System Tray:** Bind custom presets to specific `.exe` apps (ignoring silent background utilities), control volume/mute/bypass/footsteps via global hotkeys (`Ctrl+Alt+Up`, `Down`, `M`, `B`, `F`), export/import presets as `.json`, and optionally start minimized with Windows.
* **True-Identity A/B Bypass & Clean Exit Reset:** Toggle **Processed / Bypassed** for instant untouched audio comparison, and restore your exact pre-launch Windows volume, default device, and neutral Equalizer APO state on exit.

---

## What's New in v1.3.9

* Fixed `[WinError 5] Access is denied` by writing directly to `apo_live.txt` instead of creating temporary `.tmp` files in `Program Files`.
* Switched Equalizer APO reload timestamps to monotonic updates so DSP hooks never skip reloads.
* Adjusted limiter drive (`LIMITER_DRIVE_DB = 4.0`) and added a boost floor so enabling boost above `100%` never lowers overall audio level.
* Added the **Auto-reduce boost on CLIP alert** toggle switch on the **Tools** tab.

---

## Installation & Setup

### Option A: Windows Installer (Recommended)
1. Download **`VolumeBoosterPro_Setup_v1.3.9.exe`** from the [**Releases**](../../releases) page.
2. Run the installer—it automatically upgrades prior versions, installs **Equalizer APO** via `winget` if not already present, and links `apo_live.txt`.
3. Click **`Setup`** inside the app's top header bar to open Equalizer APO's **Device Selector**, ensure your active Speakers/Headphones are checked, and reboot (or restart Windows Audio) once if newly enabled.

### Option B: Run from Python Source
1. Install [Equalizer APO](https://sourceforge.net/projects/equalizerapo/) on Windows and enable it on your playback device.
2. Clone this repository and install the Python dependencies:
   ```bash
   git clone [https://github.com/egkane71/Volume-Booster-Pro.git](https://github.com/egkane71/Volume-Booster-Pro.git)
   cd Volume-Booster-Pro
   pip install -r requirements.txt
   python "volume booster.py"
