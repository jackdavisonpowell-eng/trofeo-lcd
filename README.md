# trofeo-lcd

A small background program that drives the Thermalright **Trofeo Vision 9.16"**
LCD (USB `0416:5408`) on Windows, instead of TRCC.

TRCC redraws the screen about ten times a second in bursts of up to a full CPU
core, with a bundled HWiNFO polling hardware underneath it. In games that
shows up as stutter. This does the least work that keeps the screen correct:

- reads **two** temperatures: GPU through NVIDIA's NVML, CPU through a single
  package-temperature MSR read via [PawnIO](https://pawnio.eu/). No SMBus,
  Super I/O or embedded-controller polling.
- redraws a frame (~10 ms) **only when a number on screen changes**
- resends the last frame once a second, because the panel falls back to its
  logo after 2–3 s without one
- runs at below-normal priority

## Measured

`tools/cpuburst.ps1` samples a process's CPU in 50 ms windows, because an
average hides exactly the bursts that cause stutter. Same machine (i9-9900K), same
panel and theme, 2026-09-16:

| | mean | p95 | max | 50 ms windows ≥ 50% of a core |
|---|---|---|---|---|
| TRCC | 28% | 67% | 100% | 46 / 200 |
| trofeo-lcd | 0.4% | 0% | 26% | 0 / 400 |

## Requirements

- Windows 10/11, Python 3.11+ (`pip install -r requirements.txt`)
- The panel on its WinUSB driver (TRCC's installer already sets that up)
- For CPU temperature: PawnIO plus a copy of `LibreHardwareMonitorLib.dll`
  (FanControl and LibreHardwareMonitor both ship one). Intel CPUs only.
- An NVIDIA GPU for GPU temperature

## Install

1. `pip install -r requirements.txt`
2. Copy `config.example.json` to `local/config.json` and put your theme images in
   `local/themes/`. A TRCC theme folder (`Data\USBLCD\Theme1920462\<name>`) works
   as is: `00.png` is the background, `01.png` the mask.
3. Run `install.ps1` as administrator. It stops TRCC, checks the panel, and only
   if that works disables TRCC's startup task and registers `trofeo-lcd` to run
   at logon. If the check fails, TRCC is restarted and nothing changes.

`uninstall.ps1` removes the task and brings TRCC back.

## Commands

```
python -m trofeo_lcd check            handshake, read sensors, show one frame
python -m trofeo_lcd run              the daemon
python -m trofeo_lcd render out.png   draw the theme to a file without the panel
```

Edits to `local/config.json` apply within a second, no restart. Element `x`/`y`
are the text's centre; `size_pt` is TRCC's point size.

## Notes

- It runs elevated (PawnIO needs admin), from a user-writable folder, the same
  as TRCC does.
- Only the 1920×462 / 1920×440 LY panels are handled. Other Thermalright
  screens use different protocols.

## Credits

The USB protocol comes from [trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux)'s
reverse-engineering notes (`doc/PROTOCOL_USBLCDNEW.md`), and the frame packing
is checked byte-for-byte against its implementation. GPL-3.0.
