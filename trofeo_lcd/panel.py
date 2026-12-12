"""Thermalright Trofeo Vision 9.16" LCD — USB 0416:5408, the "LY" bulk protocol.

Wire format per TRCC 2.1.6 ``USBLCDNEW.dll`` (``ThreadSendDeviceDataLY``), as
documented by trcc-linux in ``doc/PROTOCOL_USBLCDNEW.md``.

The firmware does not latch frames: without a new one every ~2-3 s it falls
back to the Thermalright logo, so the caller has to keep resending.
"""
from __future__ import annotations

import struct

import libusb_package
import usb.backend.libusb1
import usb.core
import usb.util

VID, PID = 0x0416, 0x5408
EP_OUT, EP_IN = 0x09, 0x81

CHUNK = 512          # 16-byte header + 496 bytes of JPEG
HEADER = 16
PAYLOAD = CHUNK - HEADER
WRITE_BLOCK = 4096   # TRCC writes 8 chunks per bulk transfer
MAX_JPEG_BYTES = 450_000  # TRCC never sends a frame this big; the panel drops larger ones

# PM byte from the handshake -> panel resolution (TRCC's FBL 192 family)
RESOLUTIONS = {65: (1920, 462), 66: (1920, 462), 69: (1920, 440)}


class PanelError(Exception):
    pass


class Panel:
    def __init__(self) -> None:
        backend = usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)
        dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
        if dev is None:
            raise PanelError("panel 0416:5408 not found")
        try:
            usb.util.claim_interface(dev, 0)
        except usb.core.USBError as e:
            raise PanelError(f"cannot claim panel, is TRCC still running? ({e})") from e
        self.dev = dev
        self.pm, self.sub = self._handshake()
        if self.pm not in RESOLUTIONS:
            self.close()
            raise PanelError(f"unsupported panel: PM={self.pm} SUB={self.sub}")
        self.size = RESOLUTIONS[self.pm]
        # TRCC's ImageToJpg turns widescreen frames 180 degrees unless SUB is 2-4.
        self.mount_rotation = 0 if self.sub in (2, 3, 4) else 180

    def _handshake(self) -> tuple[int, int]:
        request = bytes([0x02, 0xFF, 0, 0, 0, 0, 0, 0, 0x01]) + bytes(2048 - 9)
        self.dev.write(EP_OUT, request, 1000)
        reply = bytes(self.dev.read(EP_IN, 512, 1000))
        if len(reply) < 23 or reply[0] != 0x03 or reply[1] != 0xFF or reply[8] != 0x01:
            raise PanelError(f"unexpected handshake reply: {reply[:24].hex(' ')}")
        mode = reply[20] if reply[20] > 3 else 1
        return 64 + mode, reply[22] + 1

    def send(self, frame: bytes) -> None:
        """Send a frame built by pack_frame() and wait for the panel's ack."""
        for pos in range(0, len(frame), WRITE_BLOCK):
            self.dev.write(EP_OUT, frame[pos:pos + WRITE_BLOCK], 5000)
        self.dev.read(EP_IN, 512, 1000)

    def close(self) -> None:
        try:
            usb.util.release_interface(self.dev, 0)
        except usb.core.USBError:
            pass
        usb.util.dispose_resources(self.dev)


def pack_frame(jpeg: bytes) -> bytes:
    """Split a JPEG into LY chunks, padded to a multiple of four chunks."""
    if len(jpeg) >= MAX_JPEG_BYTES:
        raise ValueError(f"JPEG is {len(jpeg)} bytes, panel limit is {MAX_JPEG_BYTES}")
    total = len(jpeg)
    count = total // PAYLOAD + 1  # vendor quirk: an exact multiple still gets an empty last chunk
    buf = bytearray(-(-count // 4) * 4 * CHUNK)
    for i in range(count):
        size = PAYLOAD if i < count - 1 else total % PAYLOAD
        at = i * CHUNK
        struct.pack_into("<BBIHBHH", buf, at, 0x01, 0xFF, total, size, 0x01, count, i)
        buf[at + HEADER:at + HEADER + size] = jpeg[i * PAYLOAD:i * PAYLOAD + size]
    return bytes(buf)
