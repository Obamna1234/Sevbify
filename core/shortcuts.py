"""Windows shortcuts for the ready-made app (it comes as a zip, without an installer).

`create_windows_shortcuts()` puts "Sevbify" on the Desktop and in the Start menu, pointing at Sevbify.exe
and showing its logo. Uses Windows' own shortcut maker directly (make_link); PowerShell only if that fails. No UI code here.
"""
import os
import ntpath
import subprocess
import sys

NAME = "Sevbify"


def can_create():
    """Shortcuts are only made for the packaged Windows app (Sevbify.exe)."""
    return os.name == "nt" and getattr(sys, "frozen", False)


def _desktop_folder(home):
    """The real Desktop folder: on many PCs OneDrive moves it to OneDrive\\Desktop, so ask Windows."""
    if os.name == "nt":
        try:
            import winreg
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                value = os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0])
            if value and os.path.isdir(value):
                return value
        except OSError:
            pass
    return os.path.join(home, "Desktop")


def shortcut_paths():
    home = os.path.expanduser("~")
    appdata = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
    return [
        os.path.join(_desktop_folder(home), NAME + ".lnk"),
        os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", NAME + ".lnk"),
    ]


def powershell_script(target, paths):
    """The PowerShell commands that create each shortcut (single quotes doubled for safety)."""
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    lines = ["$s = New-Object -ComObject WScript.Shell"]
    for p in paths:
        lines += [
            f"$l = $s.CreateShortcut({q(p)})",
            f"$l.TargetPath = {q(target)}",
            f"$l.WorkingDirectory = {q(os.path.dirname(target))}",
            f"$l.IconLocation = {q(target + ',0')}",
            f"$l.Description = {q('Sevbify music player')}",
            "$l.Save()",
        ]
    return "; ".join(lines)


def system_program(name):
    """Full path of a Windows program (powershell, cmd) so a same-named file elsewhere is never run."""
    root = os.environ.get("SystemRoot") or r"C:\Windows"
    return {"powershell": ntpath.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
            "cmd": ntpath.join(root, "System32", "cmd.exe")}[name]


def make_link(path, target, description="Sevbify music player"):
    """Write one Windows shortcut (.lnk) by asking Windows itself (its ShellLink object), with no other program in
    between. Starting PowerShell for this, as Sevbify did before, is the kind of thing a virus scanner is wary of
    from a program it doesn't know. Raises OSError if Windows refuses."""
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        def __init__(self, text):
            super().__init__()
            ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(self))

    ole32 = ctypes.oledll.ole32                      # oledll: a failed call raises OSError by itself
    ole32.CoInitialize(None)
    link, file = ctypes.c_void_p(), ctypes.c_void_p()

    def method(obj, index, *argtypes):
        table = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(table[index])

    def call(obj, index, *args):
        types = [ctypes.c_wchar_p if isinstance(a, str) else ctypes.c_int if isinstance(a, int) else ctypes.c_void_p
                 for a in args]
        hr = method(obj, index, *types)(obj, *args)
        if hr not in (0, None) and hr < 0:
            raise OSError(f"Windows refused (0x{hr & 0xFFFFFFFF:08X})")

    try:
        ole32.CoCreateInstance(ctypes.byref(GUID("{00021401-0000-0000-C000-000000000046}")), None, 1,
                               ctypes.byref(GUID("{000214F9-0000-0000-C000-000000000046}")), ctypes.byref(link))
        call(link, 20, str(target))                              # IShellLinkW::SetPath
        call(link, 9, os.path.dirname(str(target)))              # SetWorkingDirectory
        call(link, 17, str(target), 0)                           # SetIconLocation
        call(link, 7, description)                               # SetDescription
        method(link, 0, ctypes.c_void_p, ctypes.c_void_p)(      # QueryInterface → IPersistFile
            link, ctypes.byref(GUID("{0000010B-0000-0000-C000-000000000046}")), ctypes.byref(file))
        call(file, 6, str(path), 1)                              # IPersistFile::Save
    finally:
        for obj in (file, link):
            if obj:
                method(obj, 2)(obj)                              # Release
    if not os.path.isfile(path):
        raise OSError("the shortcut wasn't written")


def create_windows_shortcuts(target=None, run=None):
    """Create the Desktop and Start-menu shortcuts. Returns (ok, message). Windows writes them itself (make_link);
    only if that fails is PowerShell asked to (as before). `run` (tests) forces the PowerShell way."""
    target = target or sys.executable
    paths = shortcut_paths()
    for p in paths:
        os.makedirs(os.path.dirname(p), exist_ok=True)
    if run is None and os.name == "nt":
        try:
            for p in paths:
                make_link(p, target)
            return True, "Added Sevbify to your Desktop and Start menu."
        except Exception:
            pass                                    # fall back to the old way below
    run = run or subprocess.run
    try:
        r = run([system_program("powershell") if os.name == "nt" else "powershell", "-NoProfile", "-Command",
                 powershell_script(target, paths)],
                capture_output=True, text=True, timeout=30, creationflags=0x08000000 if os.name == "nt" else 0)
    except Exception as e:
        return False, f"Couldn't create shortcuts: {e}"
    if getattr(r, "returncode", 1) != 0:
        return False, "Couldn't create shortcuts: " + (getattr(r, "stderr", "") or "").strip()[:300]
    return True, "Added Sevbify to your Desktop and Start menu."
