"""Opens the app's page full screen when TruthGuardian.bat starts it (D-238).

The page opens as an app window of a Chromium browser (no tabs or address bar) in full screen: the default browser when it
is Chrome, Edge, Brave or Vivaldi, otherwise Edge, which every Windows 10 and 11 has. A browser that is already running
ignores the full-screen switch for a new window, so the window gets its own profile in runtime/browser-profile (left out
of the ready-made package, scripts/build_portable.py); there the page's language and settings start fresh, and the
opening's sound may play before the first click (D-244). F11 leaves full screen. Anywhere else, or with no such
browser, the page opens as before in the default browser.
"""

import os
import subprocess
import sys
import webbrowser
from pathlib import Path

CHROMIUM = ("chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe")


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


def command(exe: Path, url: str, profile: Path) -> list[str]:
    # the opening's sound may play before the first click (D-244), in this window only
    return [str(exe), f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--start-fullscreen",
            "--autoplay-policy=no-user-gesture-required", f"--app={url}"]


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
        subprocess.Popen(command(exe, url, profile), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True)
    except OSError:
        webbrowser.open(url)
