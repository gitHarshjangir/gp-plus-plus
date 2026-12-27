"""Puts the small speech model into GP++.exe, so that the EXE understands speech all by itself.

What PyInstaller makes is a program with an archive behind it. The model goes between the two: Windows
stops reading where the program ends, and the archive is looked for from the end of the file. Nothing has
to be unpacked for it at the start; gpp/ear.py reads the model right out of the EXE when it is needed.
"""

import os
import shutil
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gpp.ear import MARK, inside, program_end


def put_inside(exe, model):
    exe = Path(exe)
    if inside(exe):
        raise ValueError(f"{exe} has a model already")
    new = exe.with_name(exe.name + ".new")
    with exe.open("rb") as old, open(model, "rb") as voice, new.open("wb") as out:
        end = program_end(old)
        old.seek(0)
        out.write(old.read(end))
        out.write(struct.pack("<8sQ", MARK, os.path.getsize(model)))
        shutil.copyfileobj(voice, out, 1 << 22)
        shutil.copyfileobj(old, out, 1 << 22)
    _set_checksum(new)
    new.replace(exe)


def _set_checksum(exe):
    """Windows does not ask for it, but a wrong one can make a virus scanner suspicious."""
    with exe.open("r+b") as file:
        file.seek(0x3C)
        place = int.from_bytes(file.read(4), "little") + 24 + 64
        file.seek(place)
        file.write(bytes(4))
        file.seek(0)
        total = size = 0
        while piece := file.read(1 << 24):
            size += len(piece)
            total += int(np.frombuffer(piece + bytes(len(piece) % 2), "<u2").sum(dtype="u8"))
        while total >> 16:
            total = (total & 0xFFFF) + (total >> 16)
        file.seek(place)
        file.write(struct.pack("<I", total + size))
