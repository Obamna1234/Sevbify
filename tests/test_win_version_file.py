"""Sevbify.exe says what it is (product, description, version) and names no person."""
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("win_version_file", os.path.join(ROOT, "tools", "win_version_file.py"))
W = importlib.util.module_from_spec(spec)
spec.loader.exec_module(W)


def test_version_numbers():
    assert W.numbers("5.0.0-beta.55") == (5, 0, 0, 55)
    assert W.numbers("5.1.2") == (5, 1, 2, 0)
    assert W.numbers("5.0.0-beta.99999") == (5, 0, 0, 65535)
    for bad in ("", "5.0", "v5.0.0", "5.0.0-beta", "5.0.0; x"):
        with pytest.raises(SystemExit):
            W.numbers(bad)


def test_the_text_is_what_pyinstaller_reads_and_matches_the_real_version():
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
        version = f.read().strip()
    out = W.text(version)
    seen = {}

    class Any:                                    # stand-ins for PyInstaller's classes: just keep what they are given
        def __init__(self, *a, **k):
            self.a, self.k = a, k
    names = {n: Any for n in ("VSVersionInfo", "FixedFileInfo", "StringFileInfo", "StringTable", "VarFileInfo", "VarStruct")}

    def string_struct(key, value):
        seen[key] = value
        return Any()
    info = eval(out, {"__builtins__": {}}, dict(names, StringStruct=string_struct))      # the file is a Python expression
    assert info.k["ffi"].k["filevers"] == W.numbers(version) == info.k["ffi"].k["prodvers"]
    assert seen["ProductName"] == "Sevbify" and seen["FileVersion"] == version == seen["ProductVersion"]
    assert seen["OriginalFilename"] == "Sevbify.exe" and "music player" in seen["FileDescription"]
    assert set(seen) == {"CompanyName", "FileDescription", "FileVersion", "InternalName", "LegalCopyright",
                         "OriginalFilename", "ProductName", "ProductVersion"}
