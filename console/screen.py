"""Rebuilds the board's picture from the tiles it sends."""
import binascii

from . import protocol as p

TILES_X = p.SCREEN_W // p.TILE_SIZE
TILES = TILES_X * (p.SCREEN_H // p.TILE_SIZE)


class Screen:
    def __init__(self):
        self.pixels = bytearray(p.SCREEN_W * p.SCREEN_H)

    def apply(self, payload):
        at = count = 0
        while at < len(payload):
            word = int.from_bytes(payload[at:at + 2], "little")
            tile, encoding = word & 0x1FF, word >> 14
            size = {p.TILE_SOLID: 1, p.TILE_TWO: 9, p.TILE_RAW: 32}.get(encoding)
            data = payload[at + 2:at + 2 + (size or 0)]
            if size is None or tile >= TILES or len(data) != size:
                raise ValueError("bad tile")
            at += 2 + size
            count += 1
            left = (tile // TILES_X) * 8 * p.SCREEN_W + (tile % TILES_X) * 8
            for y in range(8):
                if encoding == p.TILE_SOLID:
                    row = bytes([data[0] & 15]) * 8
                elif encoding == p.TILE_TWO:
                    row = bytes((data[0] >> 4) if data[1 + y] >> x & 1 else data[0] & 15 for x in range(8))
                else:
                    row = bytes(v for b in data[4 * y:4 * y + 4] for v in (b & 15, b >> 4))
                start = left + y * p.SCREEN_W
                self.pixels[start:start + 8] = row
        return count

    def framebuffer(self):
        return bytes(a | b << 4 for a, b in zip(self.pixels[::2], self.pixels[1::2]))

    def crc(self):
        return binascii.crc_hqx(self.framebuffer(), 0xFFFF)

    def rgb(self):
        return b"".join([RGB[v] for v in self.pixels])


RGB = [bytes(c) for c in p.PALETTE]
