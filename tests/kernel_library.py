"""Compiles the kernel's and games' C code for the PC."""
import ctypes
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_folder = tempfile.TemporaryDirectory()
_library = None


def library():
    global _library
    if _library is None:
        path = Path(_folder.name) / "console.so"
        subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fno-sanitize-recover", "-fno-strict-aliasing",
                        "-shared", "-fPIC", f"-I{ROOT.parent / 'riscv-soc/sw'}", 
                        *map(str, sorted((ROOT / "tests").glob("*_shim.c"))), "-o", str(path)], check=True)
        _library = ctypes.CDLL(str(path))
        _library.crc16.restype = ctypes.c_ushort
        _library.crc32.restype = ctypes.c_uint
        _library.load_field.restype = ctypes.c_uint
    return _library
