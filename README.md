<p align="center">
  <img src="app_icon.png" alt="Volume Booster Pro Logo" width="128" />
</p>

<h1 align="center">Volume Booster Pro (v1.3.8)</h1>

<p align="center">
  <strong>System-Wide Windows Volume Booster, Sub-Bass Enhancer, 10-Band Parametric EQ & 3D Spatial DSP Studio</strong><br/>
  Powered by Equalizer APO, Windows WASAPI & Python (CustomTkinter) • Coded by <strong>E.G.Kane</strong> (2026)
</p>

---

> ⚠️ **HEARING & HARDWARE SAFETY WARNING**
> This software can amplify system audio up to **300% (+26 dB preamp)** and apply heavy low-frequency boosts. Prolonged exposure to high sound pressure levels can cause **permanent hearing damage or tinnitus**, and extreme gain may damage headphones, speakers, or audio amplifiers.
>
> **Use at your own risk.** Always start at low volume levels, increase gain gradually, and keep **Smart Anti-Clipping Headroom Protection** enabled. By downloading, installing, or running this software, you assume full responsibility for your hearing and audio hardware. Provided **"AS IS"** without warranty or liability under the [MIT License](LICENSE).

---

## Key Features
* **Tandem Volume & Booster Engine (`0% – 300%`):** Seamlessly bridges native Windows Master Volume (`0%–100%`) with curved Equalizer APO preamp gain (`100%–300%`, up to `+26.0 dB`) and restores your prior Windows volume when dialed back to `100%`.
* **Sub-Bass & Punch Booster (`0% – 150% SLAM`):** Stacks a `90 Hz` low-shelf boost with targeted `55 Hz` sub-thump and `115 Hz` kick-punch filters.
* **3D Spatial Audio Engine:** Real-time Mid/Side **Stereo Width** (`0%–200%`), **Headphone Crossfeed**, **Virtual Distance** air roll-off, **HRTF Height/Elevation**, and **Center Dialogue Focus**.
* **9 Scalable Acoustic Environments:** *Car Cabin*, *Studio*, *Bathroom (Tile)*, *Hallway (Corridor)*, *Cinema*, *Concert Hall*, *Arena / Stadium*, *Cathedral*, and *Underwater* with adjustable depth/intensity (`0%–200%`).
* **10-Band Parametric EQ (`31 Hz – 16 kHz`):** Individual `-12 dB` to `+12 dB` sliders plus one-click curves (*Flat*, *Bass Boost*, *Cinema*, *Gaming*, *Vocal*).
* **Smart Anti-Clipping & Selectable Per-App Profiles:** Automatically trims headroom when stacking heavy bass with `>180%` boost, filters out silent background utilities (such as RGB lighting apps) via WASAPI peak meters, and lets you bind custom presets to specific `.exe` apps.
* **True-Identity A/B Bypass & Clean Exit Reset:** Toggle **A/B: RAW BYPASS** for instant untouched audio comparison, and restore your exact pre-launch Windows volume and neutral Equalizer APO state upon exiting.

---

## Installation & Setup

### Option A: Windows Installer (Recommended)
1. Download **`VolumeBoosterPro_Setup_v1.3.8.exe`** from the [**Releases**](../../releases) page.
2. Run the installer—it automatically upgrades prior versions, installs **Equalizer APO** via `winget` if not already present, and links `apo_live.txt`.
3. Click **`⚙ APO`** inside the app's top header bar to open Equalizer APO's **Device Selector**, ensure your active Speakers/Headphones are checked, and reboot (or restart Windows Audio) once if newly enabled.

### Option B: Run from Python Source
1. Install [Equalizer APO](https://sourceforge.net/projects/equalizerapo/) on Windows and enable it on your playback device.
2. Clone this repository and install the Python dependencies:
   ```bash
   git clone [https://github.com/egkane71/Volume-Booster-Pro.git](https://github.com/egkane71/Volume-Booster-Pro.git)
   cd Volume-Booster-Pro
   pip install customtkinter comtypes pycaw pystray Pillow winrt-runtime winrt-Windows.Media.Control
   python "volumn booster.py"
