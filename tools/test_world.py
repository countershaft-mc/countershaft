#!/usr/bin/env python3
"""Create a disposable creative world with vanilla registry references for pack checks."""

import gzip
import json
from pathlib import Path
import struct
import time


class Byte(int):
    pass


class Long(int):
    pass


def write_nbt(root):
    def string(value):
        raw = value.encode("utf-8")
        return struct.pack(">H", len(raw)) + raw

    def kind(value):
        if isinstance(value, Byte): return 1
        if isinstance(value, Long): return 4
        if isinstance(value, bool): return 1
        if isinstance(value, int): return 3
        if isinstance(value, str): return 8
        if isinstance(value, list): return 9
        if isinstance(value, dict): return 10
        raise TypeError(type(value))

    def payload(value):
        tag = kind(value)
        if tag == 1: return struct.pack(">b", value)
        if tag == 3: return struct.pack(">i", value)
        if tag == 4: return struct.pack(">q", value)
        if tag == 8: return string(value)
        if tag == 9:
            element = kind(value[0]) if value else 0
            assert all(kind(item) == element for item in value)
            return struct.pack(">Bi", element, len(value)) + b"".join(payload(item) for item in value)
        return b"".join(bytes([kind(item)]) + string(key) + payload(item) for key, item in value.items()) + b"\x00"

    return b"\x0a\x00\x00" + payload(root)


def create_world(folder):
    assert not folder.exists(), "A fresh verification world must start in an empty directory."
    dimensions = {}
    for name, settings, biome in [("overworld", "overworld", {"type": "minecraft:multi_noise", "preset": "minecraft:overworld"}),
                                   ("the_nether", "nether", {"type": "minecraft:multi_noise", "preset": "minecraft:nether"}),
                                   ("the_end", "end", {"type": "minecraft:the_end"})]:
        dimensions["minecraft:" + name] = {"type": "minecraft:" + name, "generator": {"type": "minecraft:noise", "settings": "minecraft:" + settings, "biome_source": biome}}
    data = {"DataVersion": 3955, "version": 19133, "Version": {"Id": 3955, "Name": "1.21.1", "Series": "main", "Snapshot": False},
            "LevelName": folder.name, "GameType": 1, "hardcore": False, "Difficulty": Byte(0), "allowCommands": True,
            "initialized": False, "confirmedExperimentalSettings": True, "Time": Long(6000), "DayTime": Long(6000), "LastPlayed": Long(int(time.time() * 1000)),
            "GameRules": {"doDaylightCycle": "false", "doWeatherCycle": "false"},
            "DataPacks": {"Enabled": ["vanilla", "mod_data"], "Disabled": []}, "DragonFight": {}, "bei_ExtraDragonFight": {},
            "WorldGenSettings": {"seed": Long(20261216), "generate_features": True, "bonus_chest": False, "dimensions": dimensions}}
    folder.mkdir(parents=True)
    (folder / "level.dat").write_bytes(gzip.compress(write_nbt({"Data": data}), mtime=0))
    (folder / ".countershaft-test-world").write_text("Disposable generated verification world.\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    create_world(parser.parse_args().folder)
