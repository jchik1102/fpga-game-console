"""Byte link to the board's JTAG UART through Quartus's jtag_atlantic.dll."""
import ctypes as c
import os
import time
from pathlib import Path

NAMES = {
    "open": ("?jtagatlantic_open@@YAPEAUJTAGATLANTIC@@PEBDHH0@Z", c.c_void_p, [c.c_char_p, c.c_int, c.c_int, c.c_char_p]),
    "error": ("?jtagatlantic_get_error@@YA?AW4JATL_ERROR@@PEAPEBD@Z", c.c_int, [c.POINTER(c.c_char_p)]),
    "read": ("?jtagatlantic_read@@YAHPEAUJTAGATLANTIC@@PEADI@Z", c.c_int, [c.c_void_p, c.c_char_p, c.c_uint]),
    "write": ("?jtagatlantic_write@@YAHPEAUJTAGATLANTIC@@PEBDI@Z", c.c_int, [c.c_void_p, c.c_char_p, c.c_uint]),
    "flush": ("?jtagatlantic_flush@@YAHPEAUJTAGATLANTIC@@@Z", c.c_int, [c.c_void_p]),
    "close": ("?jtagatlantic_close@@YAXPEAUJTAGATLANTIC@@@Z", None, [c.c_void_p]),
}


class LinkError(RuntimeError):
    pass


class JtagAtlantic:
    def __init__(self, quartus=None, cable=None, device=-1, instance=-1, name="fpga-game-console"):
        root = Path(quartus or os.environ.get("QUARTUS_ROOTDIR") or r"C:\intelFPGA_lite\24.1std\quartus")
        folder = root / "bin64"
        self._search = os.add_dll_directory(str(folder))
        library = c.CDLL(str(folder / "jtag_atlantic.dll"))
        self._f = {}
        for key, (symbol, result, arguments) in NAMES.items():
            function = getattr(library, symbol)
            function.restype, function.argtypes = result, arguments
            self._f[key] = function
        self._buffer = c.create_string_buffer(65536)
        self._handle = self._f["open"](cable.encode() if cable else None, device, instance, name.encode())
        if not self._handle:
            raise LinkError(f"cannot open the JTAG UART ({self._error()}); is the board connected, "
                            "programmed and not in use by another program?")

    def _error(self):
        text = c.c_char_p()
        code = self._f["error"](c.byref(text))
        return f"library error {code} {(text.value or b'').decode(errors='replace')}".strip()

    def _check(self, value, what):
        if value < 0:
            raise LinkError(f"{what} failed ({self._error()})")
        return value

    def read(self, limit=65536):
        count = self._check(self._f["read"](self._handle, self._buffer, min(limit, 65536)), "read")
        return self._buffer.raw[:count] if count else b""

    def write(self, data):
        return self._check(self._f["write"](self._handle, data, len(data)), "write") if data else 0

    def write_all(self, data, timeout=10.0):
        deadline = time.perf_counter() + timeout
        while data:
            taken = self.write(data)
            data = data[taken:]
            if taken:
                deadline = time.perf_counter() + timeout
            elif time.perf_counter() > deadline:
                raise LinkError("write timed out")
            else:
                time.sleep(0)

    def flush(self):
        self._check(self._f["flush"](self._handle), "flush")

    def close(self):
        if self._handle:
            self._f["close"](self._handle)
            self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
