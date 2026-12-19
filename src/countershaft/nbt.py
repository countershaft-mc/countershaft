"""Read and write Minecraft's NBT format, enough to rewrite structure templates.

Values keep their tag types so a file that isn't changed writes back byte for byte:
a compound is a dict of name to (type, value), and a list is (element type, [values]).
"""

import gzip
import struct

END, BYTE, SHORT, INT, LONG, FLOAT, DOUBLE, BYTE_ARRAY, STRING, LIST, COMPOUND, INT_ARRAY, LONG_ARRAY = range(13)
_SCALARS = {BYTE: ">b", SHORT: ">h", INT: ">i", LONG: ">q", FLOAT: ">f", DOUBLE: ">d"}
_ARRAYS = {BYTE_ARRAY: "b", INT_ARRAY: "i", LONG_ARRAY: "q"}


class _Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def take(self, count):
        chunk = self.data[self.at : self.at + count]
        if len(chunk) != count:
            raise ValueError("NBT data ends early")
        self.at += count
        return chunk

    def unpack(self, form):
        return struct.unpack(form, self.take(struct.calcsize(form)))[0]

    def string(self):
        return self.take(self.unpack(">H")).decode("utf-8", "surrogateescape")

    def value(self, kind):
        if kind in _SCALARS:
            return self.unpack(_SCALARS[kind])
        if kind in _ARRAYS:
            count = self.unpack(">i")
            return list(struct.unpack(f">{count}{_ARRAYS[kind]}", self.take(count * struct.calcsize(_ARRAYS[kind]))))
        if kind == STRING:
            return self.string()
        if kind == LIST:
            element, count = self.unpack(">b"), self.unpack(">i")
            return (element, [self.value(element) for _ in range(count)])
        if kind == COMPOUND:
            result = {}
            while (tag := self.unpack(">b")) != END:
                name = self.string()
                result[name] = (tag, self.value(tag))
            return result
        raise ValueError(f"Unknown NBT tag type {kind}")


def _write(out, kind, value):
    if kind in _SCALARS:
        out.append(struct.pack(_SCALARS[kind], value))
    elif kind in _ARRAYS:
        out.append(struct.pack(f">i{len(value)}{_ARRAYS[kind]}", len(value), *value))
    elif kind == STRING:
        encoded = value.encode("utf-8", "surrogateescape")
        out.append(struct.pack(">H", len(encoded)) + encoded)
    elif kind == LIST:
        element, items = value
        out.append(struct.pack(">bi", element if items else END, len(items)))
        for item in items:
            _write(out, element, item)
    elif kind == COMPOUND:
        for name, (tag, item) in value.items():
            out.append(struct.pack(">b", tag))
            _write(out, STRING, name)
            _write(out, tag, item)
        out.append(b"\x00")
    else:
        raise ValueError(f"Unknown NBT tag type {kind}")


def loads(data):
    """Parse NBT bytes, gzipped or not. Returns the root compound and its name."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    reader = _Reader(data)
    if reader.unpack(">b") != COMPOUND:
        raise ValueError("NBT root isn't a compound")
    name = reader.string()
    return reader.value(COMPOUND), name


def dumps(root, name=""):
    """Write a root compound as gzipped NBT with a fixed timestamp, so output is reproducible."""
    out = [struct.pack(">b", COMPOUND)]
    _write(out, STRING, name)
    _write(out, COMPOUND, root)
    return gzip.compress(b"".join(out), mtime=0)
