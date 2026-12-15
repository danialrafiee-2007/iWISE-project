"""Opens the app's page full screen when TruthGuardian.bat starts it (D-238).

The page opens as an app window of a Chromium browser (no tabs or address bar) in full screen: the default browser when it
is Chrome, Edge, Brave or Vivaldi, otherwise Edge, which every Windows 10 and 11 has. A browser that is already running
ignores the full-screen switch for a new window, so the window gets its own profile in runtime/browser-profile (left out
of the ready-made package, scripts/build_portable.py); there the page's language and settings start fresh, and the
opening's sound may play before the first click (D-244). F11 leaves full screen. Anywhere else, or with no such
browser, the page opens as before in the default browser.

The window draws the page at 80 % of the screen's own scale, the size the owner chose for it (D-422): the scale the
browser itself takes on the main screen, Windows' scale for it times Windows' text size (1.25 x 1.12 = 1.4 on the owner's,
as the browser reports), times 0.8, is given to the window's browser, which draws everything at that scale, as Ctrl and
minus to 80 % would. A size kept in the window's profile is not used when it starts (measured: a copy of the
owner's profile, which kept 80 %, opened at 100 %), so the two do not add up; Ctrl and plus or minus still change it.
"""

import os
import subprocess
import sys
import webbrowser
from pathlib import Path

CHROMIUM = ("chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe")
ZOOM = 0.8  # the owner's size for the page (D-422)


def _default_browser() -> Path | None:
    """The program Windows opens web links with, read from the registry."""
    import winreg

    try:
        key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            prog_id = winreg.QueryValueEx(k, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{prog_id}\shell\open\command") as k:
            command = winreg.QueryValueEx(k, "")[0]
    except OSError:
        return None
    exe = command.split('"')[1] if command.startswith('"') else command.split(" ", 1)[0]
    return Path(exe)


def chromium() -> Path | None:
    """The Chromium browser to open the page with, or None."""
    if sys.platform != "win32":
        return None
    found = _default_browser()
    if found and found.name.lower() in CHROMIUM and found.is_file():
        return found
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        edge = Path(base or "") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if base and edge.is_file():
            return edge
    return None


def screen_scale() -> float:
    """The scale a Chromium browser takes on the main screen: Windows' scale for it (1.25 for 125 %) times Windows' text
    size (Settings, Accessibility, Text size: 1.12 for 112 %); 1.0 when it cannot be read."""
    if sys.platform != "win32":
        return 1.0
    try:
        import ctypes
        from ctypes import wintypes

        user32, shcore = ctypes.windll.user32, ctypes.windll.shcore
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.MonitorFromPoint.restype = ctypes.c_void_p
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        before = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # this thread alone sees each screen's scale
        try:
            screen = user32.MonitorFromPoint(wintypes.POINT(0, 0), 1)  # the main screen
            percent = ctypes.c_uint(0)
            if shcore.GetScaleFactorForMonitor(ctypes.c_void_p(screen), ctypes.byref(percent)) != 0 or not 50 <= percent.value <= 500:
                return 1.0
            return percent.value / 100 * _text_size()
        finally:
            if before:
                user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(before))
    except (AttributeError, OSError, ValueError):
        return 1.0


def _text_size() -> float:
    """Windows' text size (1.0 unless the person made text bigger), which the browser multiplies its scale by."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Accessibility") as k:
            percent = int(winreg.QueryValueEx(k, "TextScaleFactor")[0])
    except (OSError, ValueError):
        return 1.0
    return percent / 100 if 100 <= percent <= 225 else 1.0


def command(exe: Path, url: str, profile: Path, scale: float | None = None) -> list[str]:
    # the opening's sound may play before the first click (D-244), in this window only
    sized = [f"--force-device-scale-factor={round(scale, 3):g}"] if scale else []
    return [str(exe), f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--start-fullscreen",
            "--autoplay-policy=no-user-gesture-required", *sized, f"--app={url}"]


def open_page(url: str, root: Path) -> None:
    """The page in a full-screen app window, or in the default browser when there is no Chromium browser."""
    exe = chromium()
    if exe is None:
        webbrowser.open(url)
        return
    profile = root / "runtime" / "browser-profile"
    profile.mkdir(parents=True, exist_ok=True)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    try:
        subprocess.Popen(command(exe, url, profile, ZOOM * screen_scale()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True)
    except OSError:
        webbrowser.open(url)
