"""Where the quick listener finds its model: in the folder next to GP++.exe, or inside GP++.exe."""

import ctypes
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gpp import ear
from gpp.ear import Ear, inside, program_end
from tools.put_inside import put_inside

ARCHIVE = b"what PyInstaller adds" * 500 + b"the end"


class InsideTest(unittest.TestCase):
    """A model between the program and the archive that PyInstaller puts behind it."""

    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.place = Path(place.name)
        with open(sys.executable, "rb") as real:  # a real program, without its signature
            end = program_end(real)
            real.seek(0)
            self.program = real.read(end)
        self.exe = self.place / "GP++.exe"
        self.exe.write_bytes(self.program + ARCHIVE)
        self.model = self.place / "model.bin"
        self.model.write_bytes(os.urandom(70_001))

    def test_a_program_without_one(self):
        self.assertIsNone(inside(self.exe))
        self.assertIsNone(inside(self.place / "not there.exe"))
        self.assertIsNone(inside(self.model))
        self.exe.write_bytes(self.program)
        self.assertIsNone(inside(self.exe))

    def test_the_model_comes_out_as_it_went_in(self):
        put_inside(self.exe, self.model)
        begin, length = inside(self.exe)
        self.assertEqual(self.exe.read_bytes()[begin:begin + length], self.model.read_bytes())

    def test_everything_else_stays_as_it_was(self):
        put_inside(self.exe, self.model)
        now = self.exe.read_bytes()
        checksum = struct.unpack_from("<I", now, 0x3C)[0] + 88
        self.assertEqual(now[:checksum] + self.program[checksum:checksum + 4] + now[checksum + 4:len(self.program)], self.program)
        self.assertTrue(now.endswith(self.model.read_bytes() + ARCHIVE))
        self.assertEqual(sorted(p.name for p in self.place.iterdir()), ["GP++.exe", "model.bin"])

    def test_windows_agrees_with_the_checksum(self):
        for size in (70_001, 70_002):
            self.exe.write_bytes(self.program + ARCHIVE)
            self.model.write_bytes(os.urandom(size))
            put_inside(self.exe, self.model)
            written, right = ctypes.c_uint32(), ctypes.c_uint32()
            ctypes.WinDLL("imagehlp").MapFileAndCheckSumW(str(self.exe), ctypes.byref(written), ctypes.byref(right))
            self.assertEqual((written.value, bool(right.value)), (right.value, True))

    def test_a_program_gets_only_one(self):
        put_inside(self.exe, self.model)
        with self.assertRaises(ValueError):
            put_inside(self.exe, self.model)

    def test_the_file_in_the_folder_goes_first(self):
        put_inside(self.exe, self.model)
        library = mock.Mock()
        library.whisper_init_from_file_with_params.return_value = "from the folder"
        library.whisper_init_from_buffer_with_params.return_value = "from the program"
        both = Ear(self.model, self.exe)
        self.assertEqual(both._open(library, "wish"), "from the folder")
        library.whisper_init_from_file_with_params.return_value = None  # that file is damaged
        self.assertEqual(both._open(library, "wish"), "from the program")
        self.assertEqual(Ear(self.place / "no model.bin", self.exe)._open(library, "wish"), "from the program")
        self.assertIsNone(Ear(self.model)._open(library, "wish"))

    def test_the_library_gets_the_whole_model(self):
        put_inside(self.exe, self.model)
        seen = []

        def load(capsule, length, wish):
            get = ctypes.pythonapi.PyCapsule_GetPointer
            get.restype, get.argtypes = ctypes.c_void_p, (ctypes.py_object, ctypes.c_char_p)
            seen.append(ctypes.string_at(get(capsule, None), length))
            return "a model"
        library = mock.Mock(whisper_init_from_buffer_with_params=load)
        self.assertEqual(Ear(self.place / "no model.bin", self.exe)._open(library, "wish"), "a model")
        self.assertEqual(seen, [self.model.read_bytes()])
        self.exe.unlink()  # the file is let go of again

    def test_a_cut_off_model_is_a_damaged_one(self):
        put_inside(self.exe, self.model)
        self.exe.write_bytes(self.exe.read_bytes()[:len(self.program) + 5000])
        self.assertIsNone(Ear(self.place / "no model.bin", self.exe)._open(mock.Mock(), "wish"))

    def test_whether_it_is_there(self):
        nowhere = self.place / "no model.bin"
        self.assertTrue(Ear(self.model).there)
        self.assertFalse(Ear(nowhere).there)
        self.assertFalse(Ear(nowhere, self.exe).there)
        put_inside(self.exe, self.model)
        self.assertTrue(Ear(nowhere, self.exe).there)

    def test_the_exe_looks_into_itself(self):
        put_inside(self.exe, self.model)
        with mock.patch.object(ear, "sys", mock.Mock(frozen=True, executable=str(self.exe))), mock.patch.dict(os.environ):
            os.environ.pop("GPP_VOICE", None)
            self.assertTrue(Ear().there)   # there is no folder "voice" next to it


if __name__ == "__main__":
    unittest.main()
