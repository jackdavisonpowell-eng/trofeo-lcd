"""Temperature sources that poll as little hardware as possible.

GPU: NVML, the NVIDIA driver's own library — no extra kernel driver.
CPU: one package-temperature MSR read through PawnIO (installed with FanControl /
LibreHardwareMonitor). No SMBus, Super I/O or embedded-controller access, which
is the kind of polling that shows up as game stutter. PawnIO needs admin.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt

PAWNIO_LIB = r"C:\Program Files\PawnIO\PawnIOLib.dll"
IA32_TEMPERATURE_TARGET = 0x1A2
IA32_PACKAGE_THERM_STATUS = 0x1B1


class GpuTemp:
    def __init__(self, index: int = 0) -> None:
        self.nvml = ctypes.WinDLL("nvml.dll")
        if rc := self.nvml.nvmlInit_v2():
            raise OSError(f"nvmlInit_v2 failed: {rc}")
        self.handle = ctypes.c_void_p()
        if rc := self.nvml.nvmlDeviceGetHandleByIndex_v2(ctypes.c_uint(index), ctypes.byref(self.handle)):
            raise OSError(f"nvmlDeviceGetHandleByIndex_v2 failed: {rc}")

    def read(self) -> float | None:
        temp = ctypes.c_uint()
        rc = self.nvml.nvmlDeviceGetTemperature(self.handle, 0, ctypes.byref(temp))  # 0 = GPU core
        return float(temp.value) if rc == 0 else None


class CpuTemp:
    """Intel package temperature: TjMax minus the digital readout in MSR 0x1B1."""

    def __init__(self, msr_module: str) -> None:
        lib = ctypes.WinDLL(PAWNIO_LIB)
        lib.pawnio_open.argtypes = [ctypes.POINTER(wt.HANDLE)]
        lib.pawnio_load.argtypes = [wt.HANDLE, ctypes.c_char_p, ctypes.c_size_t]
        lib.pawnio_execute.argtypes = [
            wt.HANDLE, ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_uint64), ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint64), ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        for fn in (lib.pawnio_open, lib.pawnio_load, lib.pawnio_execute):
            fn.restype = ctypes.c_long
        self.lib = lib
        self.handle = wt.HANDLE()
        if hr := lib.pawnio_open(ctypes.byref(self.handle)):
            raise OSError(f"pawnio_open failed: 0x{hr & 0xFFFFFFFF:08x} (needs admin)")
        with open(msr_module, "rb") as f:
            blob = f.read()
        if hr := lib.pawnio_load(self.handle, blob, len(blob)):
            raise OSError(f"pawnio_load failed: 0x{hr & 0xFFFFFFFF:08x}")
        self.tjmax = (self._msr(IA32_TEMPERATURE_TARGET) >> 16) & 0xFF or 100

    def _msr(self, index: int) -> int:
        inp = (ctypes.c_uint64 * 1)(index)
        out = (ctypes.c_uint64 * 1)()
        returned = ctypes.c_size_t()
        if hr := self.lib.pawnio_execute(self.handle, b"ioctl_read_msr", inp, 1, out, 1, ctypes.byref(returned)):
            raise OSError(f"MSR 0x{index:x} read failed: 0x{hr & 0xFFFFFFFF:08x}")
        return out[0]

    def read(self) -> float | None:
        return float(self.tjmax - ((self._msr(IA32_PACKAGE_THERM_STATUS) >> 16) & 0x7F))
