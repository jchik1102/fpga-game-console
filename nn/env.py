"""Python interface to the Snake environment in env.c."""
import ctypes
import functools
import subprocess
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
INPUTS = 176
_folder = tempfile.TemporaryDirectory()
SIMPLE, TEACHER = 1, 2


@functools.cache
def build():
    out = Path(_folder.name) / "snake_env.so"
    subprocess.run(["gcc", "-O3", "-march=native", "-fopenmp", "-Wall", "-Wextra", "-shared", "-fPIC", str(ROOT / "nn/env.c"), "-o", str(out)], check=True)
    library = ctypes.CDLL(str(out))
    library.env_new.restype = ctypes.c_void_p
    return library


def pointer(array):
    return array.ctypes.data_as(ctypes.c_void_p)


class Env:
    def __init__(self, seeds):
        self.c, self.n = build(), len(seeds)
        seeds = np.asarray(seeds, np.uint32)
        self.games = ctypes.c_void_p(self.c.env_new(self.n, pointer(seeds)))

    def __del__(self):
        self.c.env_free(self.games)

    def look(self, teach=False):
        inputs, turns = np.empty((self.n, INPUTS), np.int8), np.empty(self.n, np.uint8)
        self.c.env_look(self.games, pointer(inputs), pointer(turns) if teach else None)
        return inputs, turns

    def step(self, turns, again=False):
        over, score = np.empty(self.n, np.int32), np.empty(self.n, np.int32)
        self.c.env_step(self.games, pointer(np.asarray(turns, np.uint8)), int(again), pointer(over), pointer(score))
        return over, score


def play(player, seeds):
    seeds = np.asarray(seeds, np.uint32)
    over, score = np.empty(len(seeds), np.int32), np.empty(len(seeds), np.int32)
    build().env_play(player, len(seeds), pointer(seeds), pointer(over), pointer(score))
    return over, score
