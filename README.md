<p align="center">
  <img src="app_icon.png" alt="Volume Booster Pro Logo" width="128" />
</p>

<h1 align="center">Volume Booster Pro (v1.3.7)</h1>

<p align="center">
  <strong>Studio-Style Windows Volume Booster, 32-Bar Live Spectrum Analyzer, 10-Band + Parametric EQ &amp; 3D Spatial DSP</strong><br/>
  Powered by Equalizer APO, Windows WASAPI &amp; Python (CustomTkinter) • Coded by <strong>E.G.Kane</strong> (2026)
</p>

---

> ⚠️ **HEARING & HARDWARE SAFETY WARNING**
> This software can amplify system audio up to **300% (+26 dB preamp)** and apply heavy low-frequency boosts. Prolonged exposure to high sound pressure levels can cause **permanent hearing damage or tinnitus**, and extreme gain may damage headphones, speakers, or audio amplifiers.
>
> **Use at your own risk.** Keep the built-in **200% Maximum Boost Safety Cap** enabled unless you specifically confirm higher gain, start at low volume, and keep **Smart Anti-Clipping Headroom Protection** ON. Provided **"AS IS"** without warranty or liability under the [MIT License](LICENSE).

---

## What's New in v1.3.7
* **Studio Rack Redesign:** Light brushed-metal faceplate, custom-drawn rectangular faders with tick marks and keyboard arrow support, and a horizontal `0–300%` segmented output meter with a live **WASAPI peak meter & `CLIP` indicator**.
* **32-Bar Live Spectrum Analyzer:** Real-time FFT loopback visualizer with falling peak markers stacked directly above the glowing, draggable **EQ response curve**.
* **5-Band Parametric EQ & AutoEq Headphone Library (*Studio* Tab):** Configure `PK` / `LSC` / `HSC` bands, search and import AutoEq headphone correction profiles directly from GitHub, switch audio output devices, and toggle **Night Mode**.
* **Non-Destructive `FPS Footsteps` Mode:** Layers narrow `80 Hz`, `220 Hz`, `2.8 kHz`, and `5.5 kHz` boosts over your existing sound without ruining music or explosions. Adjustable strength (`50%–150%`) and `Ctrl+Alt+F` toggle.
* **Safety Cap, L/R Balance & Hotkeys (*Tools* Tab):** Default `200%` boost limit (with confirmation prompt above `200%`), left/right balance, **Start with Windows (minimized)**, preset import/export, and global hotkeys:
  * `Ctrl+Alt+Up` / `Down`: Volume ±10%
  * `Ctrl+Alt+M`: Mute toggle
  * `Ctrl+Alt+B`: A/B Bypass toggle
  * `Ctrl+Alt+F`: FPS Footsteps toggle
* **Quick Control Resets:** Double-click or right-click any fader or EQ curve point to return it to its preset value, or click **Reset to preset** in the header.
* **Full Exit Restoration:** Uses `session.json` to restore pre-launch Windows volume, mute state, original output device, and neutral Equalizer APO passthrough when exiting.

---

## Core Features
* **Tandem Volume & Booster Engine (`0% – 300%`):** Seamlessly bridges native Windows Master Volume (`0%–100%`) with curved Equalizer APO preamp gain (`100%–300%`, up to `+26.0 dB`).
* **Sub-Bass Booster (`0% – 150%`):** Stacks a `90 Hz` low-shelf boost with targeted `55 Hz` sub-thump and `115 Hz` kick-punch filters.
* **3D Spatial Audio & 9 Acoustic Environments:** Stereo width (`0%–200%`), headphone crossfeed, virtual distance, HRTF height/elevation, center dialogue focus, and 9 scalable room environments (*Car Cabin*, *Studio*, *Bathroom (Tile)*, *Hallway (Corridor)*, *Cinema*, *Concert Hall*, *Arena / Stadium*, *Cathedral*, *Underwater*).
* **10-Band Graphic EQ (`31 Hz – 16 kHz`):** Individual `-12 dB` to `+12 dB` faders plus one-click curves (*Flat*, *Bass Boost*, *Cinema*, *Gaming*, *Vocal*).
* **Per-Device & Per-App Auto-Switching:** Automatically loads saved presets per output device and monitors live WASAPI audio sessions so silent background utilities don't trigger false switches.

---

## Installation & Setup

### Option A: Windows Installer (Recommended)
1. Download **`VolumeBoosterPro_Setup_v1.3.7.exe`** from the [**Releases**](../../releases) page.
2. Run the installer—it automatically upgrades prior versions, installs **Equalizer APO** via `winget` if not already present, and links `apo_live.txt`.
3. Click **`Setup`** in the top header bar to open Equalizer APO's **Device Selector**, ensure your active Speakers/Headphones are checked, and reboot once if newly enabled.

### Option B: Run from Python Source
1. Install [Equalizer APO](https://sourceforge.net/projects/equalizerapo/) on Windows and enable it on your playback device.
2. Clone this repository and install dependencies:
   ```bash
   git clone [https://github.com/egkane71/Volume-Booster-Pro.git](https://github.com/egkane71/Volume-Booster-Pro.git)
   cd Volume-Booster-Pro
   pip install -r requirements.txt
   python "volumn booster.py"
