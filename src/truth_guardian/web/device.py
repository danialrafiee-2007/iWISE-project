"""What this computer has, for Check an agent's device fit (the owner's word, 2026-12-06): the processor's cores, the
memory, the graphics card, and whether TG5's reader and the writer are here and up.

On a strong computer the page asks TG5 by itself once a run ends; on one like the team's laptop (8 cores, 16 GB) it
offers a button with the time measured there, since TG5 holds about 10 GB at its peak and takes some 40 s a run.
The two models are never up together either way (media.ONE_MODEL). The graphics card is named only: every model here
runs on the processor (--n-gpu-layers 0). Standard library only; nothing leaves this computer.
"""

import ctypes
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

STRONG_RAM_GB = 32  # the app's models (about 13.6 GB) and TG5's peak (about 10 GB) side by side, with room
STRONG_CORES = 12
# TG5 on the team's laptop (D-273): the model loads in 7 s from the disk cache and reads a run of 1,269 to 1,686 tokens
# in 40 to 44 s on 8 cores, about 10 GB at its peak; its first start reads 13 GB from the disk.
MEASURED = {"where": "the team's laptop", "cores": 8, "ram_gb": 16, "seconds": 42, "tokens": [1269, 1686], "load_seconds": 7, "peak_gb": 10}


def memory_gb() -> tuple[float | None, float | None]:
    """(total, available) memory in GB; (None, None) where it cannot be read."""
    if sys.platform == "win32":

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("available", ctypes.c_ulonglong),
                        ("page_total", ctypes.c_ulonglong), ("page_available", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                        ("virtual_available", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]

        status = Status()
        status.length = ctypes.sizeof(Status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return round(status.total / 2**30, 1), round(status.available / 2**30, 1)
        return None, None
    try:
        info = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line)
        kb = lambda key: int(info[key].split()[0])
        return round(kb("MemTotal") / 2**20, 1), round(kb("MemAvailable") / 2**20, 1)
    except (OSError, KeyError, ValueError):
        return None, None


@lru_cache(maxsize=1)
def graphics() -> tuple[str, ...]:
    """The graphics cards' names, read once (Windows: Win32_VideoController); none where they cannot be read."""
    if sys.platform != "win32":
        return ()
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-CimInstance Win32_VideoController).Name"],
                             capture_output=True, text=True, timeout=10, creationflags=flags).stdout
    except (OSError, subprocess.SubprocessError):
        return ()
    return tuple(line.strip() for line in out.splitlines() if line.strip())


def strong(cores: int | None, total_gb: float | None) -> bool:
    return bool(cores and total_gb and cores >= STRONG_CORES and total_gb >= STRONG_RAM_GB)


def estimate_seconds(cores: int | None) -> int:
    """TG5's time for a run like those measured, scaled from the team's laptop by the cores (the reading is bound by the
    processor's arithmetic)."""
    return round(MEASURED["seconds"] * MEASURED["cores"] / max(1, cores or MEASURED["cores"]))


def report(root: Path) -> dict:
    from truth_guardian.media import vision
    from truth_guardian.rag import agentjudge

    cores = os.cpu_count()
    total, available = memory_gb()
    judge = agentjudge.model_file(root)
    return {
        "cores": cores,
        "ram_gb": total,
        "available_gb": available,
        "graphics": list(graphics()),
        "strong": strong(cores, total),
        "judge": {"present": judge is not None and agentjudge.enabled(), "gb": round(judge.stat().st_size / 1e9, 1) if judge else None,
                  "up": agentjudge.running(), "seconds": estimate_seconds(cores)},
        "writer": {"present": vision.files_present(), "up": vision.server().running()},
        "measured": dict(MEASURED),
        "rule": {"strong_cores": STRONG_CORES, "strong_ram_gb": STRONG_RAM_GB},
    }
