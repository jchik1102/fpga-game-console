"""Shared base of the game tests."""
import ctypes
import shutil
import unittest

from console import protocol as p
from tests.kernel_library import library


@unittest.skipUnless(shutil.which("gcc"), "needs gcc (run in WSL)")
class GameCase(unittest.TestCase):
    NAME = ""

    @classmethod
    def setUpClass(cls):
        cls.c = library()
        cls.fb = (ctypes.c_ubyte * (p.SCREEN_W * p.SCREEN_H // 2)).in_dll(cls.c, "framebuffer")
        cls.out = (ctypes.c_int * 512)()

    def start(self, seed):
        getattr(self.c, self.NAME + "_start")(ctypes.c_uint(seed))
        self.held = 0

    def frame(self, keys=0):
        getattr(self.c, self.NAME + "_update")(keys, keys & ~self.held)
        self.held = keys

    def tap(self, key):
        self.frame(key)
        self.frame(0)

    def state(self):
        return list(self.out[:getattr(self.c, self.NAME + "_state")(self.out)])

    def pixel(self, x, y):
        return self.fb[(y * p.SCREEN_W + x) // 2] >> 4 * (x & 1) & 15

    def area(self, x, y, w, h):
        return [self.pixel(i, j) for j in range(y, y + h) for i in range(x, x + w)]
