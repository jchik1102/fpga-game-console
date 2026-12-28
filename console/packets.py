"""Packets on the link: COBS framing, CRC-16 and sequence numbers."""
import binascii

from . import protocol as p


def cobs_encode(data):
    out = bytearray()
    for block in bytes(data).split(b"\0"):
        while len(block) >= 254:
            out += b"\xff" + block[:254]
            block = block[254:]
        out += bytes([len(block) + 1]) + block
    return bytes(out)


def cobs_decode(data):
    out, at = bytearray(), 0
    while at < len(data):
        code = data[at]
        if code == 0 or at + code > len(data):
            raise ValueError("bad COBS block")
        out += data[at + 1:at + code]
        at += code
        if at < len(data) and code != 255:
            out.append(0)
    return bytes(out)


def encode(kind, sequence, payload=b""):
    raw = bytes([kind, sequence & 0xFF]) + payload
    return cobs_encode(raw + binascii.crc_hqx(raw, 0xFFFF).to_bytes(2, "little")) + b"\0"


class Decoder:

    def __init__(self):
        self.partial = bytearray()
        self.expected = None
        self.bad = self.lost = 0
        self.before_hello = 0

    def feed(self, data):
        self.partial += data
        *whole, rest = bytes(self.partial).split(b"\0")
        self.partial = bytearray(rest)
        packets = []
        for block in whole:
            if not block:
                continue
            try:
                raw = cobs_decode(block)
                if len(raw) < 4 or binascii.crc_hqx(raw[:-2], 0xFFFF) != int.from_bytes(raw[-2:], "little"):
                    raise ValueError("bad CRC")
            except ValueError:
                self.bad += 1
                continue
            if raw[0] == p.B2P_HELLO:
                self.expected = raw[1]
                self.before_hello = self.bad + self.lost
            if self.expected is not None and raw[1] != self.expected:
                self.lost += (raw[1] - self.expected) & 0xFF
            self.expected = (raw[1] + 1) & 0xFF
            packets.append((raw[0], raw[2:-2]))
        return packets
