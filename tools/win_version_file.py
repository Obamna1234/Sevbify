"""The "version information" for Sevbify.exe (what Windows shows under Properties > Details), printed in the form
PyInstaller's --version-file takes:

    python tools/win_version_file.py > version_info.txt

A program with no product name, description or version looks anonymous to Windows and to virus scanners; this says
what the file is. It names the project only (no person)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def numbers(version):
    """'5.0.0-beta.55' -> (5, 0, 0, 55); '5.1.2' -> (5, 1, 2, 0). Four numbers, each 0-65535, as Windows wants."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-[a-z]+\.(\d+))?", version.strip())
    if not m:
        raise SystemExit(f"unexpected version: {version!r}")
    return tuple(min(int(x or 0), 65535) for x in m.groups())


def text(version):
    version = version.strip()
    four = numbers(version)
    return f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={four}, prodvers={four}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Sevbify (open source project)'),
      StringStruct('FileDescription', 'Sevbify music player'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'Sevbify'),
      StringStruct('LegalCopyright', 'MIT License. Source: github.com/Obamna1234/Sevbify'),
      StringStruct('OriginalFilename', 'Sevbify.exe'),
      StringStruct('ProductName', 'Sevbify'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


if __name__ == "__main__":
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
        sys.stdout.write(text(f.read()))
