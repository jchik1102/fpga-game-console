"""Writes the console's pictures as an animated GIF."""
from . import protocol as p


def _lzw(pixels):
    clear, end = 16, 17
    out, buffer, bits = bytearray(), 0, 0
    table, width, following = {bytes([i]): i for i in range(16)}, 5, 18

    def emit(code):
        nonlocal buffer, bits
        buffer |= code << bits
        bits += width
        while bits >= 8:
            out.append(buffer & 255)
            buffer >>= 8
            bits -= 8

    emit(clear)
    run = b""
    for value in pixels:
        longer = run + bytes([value])
        if longer in table:
            run = longer
            continue
        emit(table[run])
        if following < 4096:
            table[longer] = following
            if following == 1 << width:
                width += 1
            following += 1
        else:
            emit(clear)
            table, width, following = {bytes([i]): i for i in range(16)}, 5, 18
        run = bytes([value])
    emit(table[run])
    emit(end)
    if bits:
        out.append(buffer & 255)
    return bytes(out)


def write(path, frames, scale=2):
    w, h = p.SCREEN_W * scale, p.SCREEN_H * scale
    data = bytearray(b"GIF89a" + w.to_bytes(2, "little") + h.to_bytes(2, "little") + b"\xf3\0\0" + b"".join(map(bytes, p.PALETTE)))
    data += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\0\0\0"
    before = None
    for pixels, seconds in frames:
        rows = [pixels[y * p.SCREEN_W:(y + 1) * p.SCREEN_W] for y in range(p.SCREEN_H)]
        changed = [y for y in range(p.SCREEN_H) if before is None or rows[y] != before[y]] or [0]
        top, bottom = changed[0], changed[-1] + 1
        big = b"".join(bytes(v for v in row for _ in range(scale)) * scale for row in rows[top:bottom])
        data += b"\x21\xf9\x04\x04" + max(2, round(seconds * 100)).to_bytes(2, "little") + b"\0\0"
        data += b"\x2c\0\0" + (top * scale).to_bytes(2, "little") + w.to_bytes(2, "little") + ((bottom - top) * scale).to_bytes(2, "little") + b"\0\x04"
        packed = _lzw(big)
        for i in range(0, len(packed), 255):
            data += bytes([len(packed[i:i + 255])]) + packed[i:i + 255]
        data += b"\0"
        before = rows
    data += b";"
    with open(path, "wb") as f:
        f.write(data)
    return len(data)
