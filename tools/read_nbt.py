#!/usr/bin/env python3
"""Read the small amount of world NBT needed for release verification."""

import gzip
import io
import struct


def read_level(path):
    data = path.read_bytes()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    stream = io.BytesIO(data)

    def unpack(fmt):
        size = struct.calcsize(fmt)
        raw = stream.read(size)
        assert len(raw) == size, "Truncated NBT value"
        return struct.unpack(fmt, raw)[0]

    def string():
        return stream.read(unpack(">H")).decode("utf-8", errors="replace")

    def payload(tag):
        formats = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}
        if tag in formats:
            return unpack(formats[tag])
        if tag == 7:
            return stream.read(unpack(">i"))
        if tag == 8:
            return string()
        if tag == 9:
            inner, length = unpack(">B"), unpack(">i")
            return [payload(inner) for _ in range(length)]
        if tag == 10:
            result = {}
            while inner := unpack(">B"):
                name = string()
                result[name] = payload(inner)
            return result
        if tag in {11, 12}:
            length = unpack(">i")
            return [unpack(">i" if tag == 11 else ">q") for _ in range(length)]
        raise ValueError(f"Unsupported NBT tag {tag}")

    root_tag = unpack(">B")
    string()
    return payload(root_tag)
