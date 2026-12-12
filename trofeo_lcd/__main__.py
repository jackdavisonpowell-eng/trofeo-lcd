"""trofeo-lcd: drive the Trofeo Vision 9.16" LCD without TRCC.

  python -m trofeo_lcd check            handshake, read sensors, show one frame
  python -m trofeo_lcd run              the daemon (what the startup task runs)
  python -m trofeo_lcd render out.png   draw the theme to a file, no panel needed
"""
from __future__ import annotations

import argparse
import ctypes
import json
import logging
import logging.handlers
import os
import sys
import time
from pathlib import Path

import usb.core

from .panel import Panel, PanelError, pack_frame
from .render import Theme, encode
from .sensors import CpuTemp, GpuTemp

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / "local"
log = logging.getLogger("trofeo-lcd")


def load_config(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    for key in ("background", "mask", "msr_module"):
        if cfg.get(key):
            cfg[key] = str((path.parent / cfg[key]).resolve())
    return cfg


def open_sensors(cfg: dict) -> dict:
    sensors = {}
    for name, make in (("cpu_temp", lambda: CpuTemp(cfg["msr_module"])), ("gpu_temp", GpuTemp)):
        try:
            sensors[name] = make()
        except Exception as e:  # a missing sensor shows "--", it doesn't stop the screen
            log.warning("%s unavailable: %s", name, e)
    return sensors


def read_sensors(sensors: dict) -> dict:
    readings = {}
    for name, sensor in sensors.items():
        try:
            readings[name] = sensor.read()
        except OSError:
            readings[name] = None
    return readings


def cmd_check(args) -> int:
    cfg = load_config(args.config)
    sensors = open_sensors(cfg)
    readings = read_sensors(sensors)
    print("sensors:", readings)
    panel = Panel()
    print(f"panel: PM={panel.pm} SUB={panel.sub} size={panel.size[0]}x{panel.size[1]} mount_rotation={panel.mount_rotation}")
    theme = Theme(cfg, panel.size)
    t0 = time.perf_counter()
    frame = pack_frame(encode(theme.draw(theme.texts(readings)), panel.mount_rotation + cfg.get("orientation", 0), cfg.get("jpeg_quality", 90)))
    t1 = time.perf_counter()
    panel.send(frame)
    t2 = time.perf_counter()
    print(f"frame: {len(frame)} bytes, render+encode {1000 * (t1 - t0):.1f} ms, send {1000 * (t2 - t1):.1f} ms")
    for _ in range(int(args.hold)):  # keep it up long enough to look at
        time.sleep(1)
        panel.send(frame)
    panel.close()
    return 0


def cmd_render(args) -> int:
    cfg = load_config(args.config)
    theme = Theme(cfg, tuple(cfg.get("size", (1920, 462))))
    theme.draw(theme.texts({"cpu_temp": args.cpu, "gpu_temp": args.gpu})).save(args.out)
    return 0


def cmd_run(args) -> int:
    LOCAL.mkdir(exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(LOCAL / "trofeo.log", maxBytes=1_000_000, backupCount=1)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    # Stay out of the game's way: below-normal priority for the whole process.
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)

    cfg_mtime = None
    cfg = sensors = panel = theme = frame = shown = None
    while True:
        started = time.monotonic()
        try:
            mtime = os.stat(args.config).st_mtime
            if mtime != cfg_mtime:  # edits to config.json apply without a restart
                cfg, cfg_mtime, theme = load_config(args.config), mtime, None
                if sensors is None:
                    sensors = open_sensors(cfg)
                log.info("config loaded")
            if panel is None:
                panel, theme = Panel(), None
                log.info("panel connected: PM=%d SUB=%d", panel.pm, panel.sub)
            if theme is None:
                theme, shown = Theme(cfg, panel.size), None
            texts = theme.texts(read_sensors(sensors))
            if texts != shown:  # only redraw when a number on screen changes
                rotation = panel.mount_rotation + cfg.get("orientation", 0)
                frame = pack_frame(encode(theme.draw(texts), rotation, cfg.get("jpeg_quality", 90)))
                shown = texts
            panel.send(frame)  # resent every tick: the panel reverts to its logo without frames
        except (PanelError, usb.core.USBError) as e:
            log.warning("panel: %s", e)
            if panel is not None:
                panel.close()
            panel = None
            time.sleep(5)
        except Exception:
            log.exception("unexpected error")
            time.sleep(5)
        interval = cfg.get("interval_s", 1.0) if cfg else 1.0
        time.sleep(max(0.0, interval - (time.monotonic() - started)))


def main() -> int:
    ap = argparse.ArgumentParser(prog="trofeo-lcd", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=LOCAL / "config.json")
    sub = ap.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check")
    check.add_argument("--hold", type=float, default=10, help="seconds to keep the frame up")
    sub.add_parser("run")
    render = sub.add_parser("render")
    render.add_argument("out")
    render.add_argument("--cpu", type=float, default=38)
    render.add_argument("--gpu", type=float, default=44)
    args = ap.parse_args()
    return {"check": cmd_check, "run": cmd_run, "render": cmd_render}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
