"""Lock the online helpers' keys for the judges into deploy/api-keys.enc, which may go to GitHub.

    python scripts/make_api_keys.py

It takes from free.local.env only the settings the app reads (truth_guardian.rag.free.KEYS: the keys of Groq, NVIDIA,
Cloudflare with its accounts, Mistral, OpenRouter and Tavily, and the model names); every other line, such as a Hugging
Face token, stays out. They are encrypted with AES-256 by the lock in Get-Truth-Guardian.bat, which holds the key
(KEYS_PASS) and opens the file into the project's free.local.env when it installs. The file is then opened again here
and compared with what went in. No key is ever printed: only the names that went in and those left out.
Run it again after a key changes; the keys expire after the competition.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

from truth_guardian.rag.free import KEYS

ROOT = Path(__file__).resolve().parents[1]
BAT = ROOT / "Get-Truth-Guardian.bat"
SOURCE = ROOT / "free.local.env"
# The same reader as the installer's step 5: the PowerShell between the #KEYS: and #PS1: marks of the .bat.
RUN = "$t=[IO.File]::ReadAllText($env:SELF); $a=$t.IndexOf('#'+'KEYS:'); $b=$t.IndexOf('#'+'PS1:'); & ([ScriptBlock]::Create($t.Substring($a+6, $b-$a-6)))"


def lock(mode: str, data: bytes = b"") -> bytes:
    text = BAT.read_text(encoding="ascii")
    env = dict(os.environ, SELF=str(BAT), APP=str(ROOT), TG_KEYS_MODE=mode)
    env["KEYS_FILE"] = re.search(r'^set "KEYS_FILE=([^"]+)"\r?$', text, re.M).group(1)
    env["KEYS_PASS"] = re.search(r'^set "KEYS_PASS=([0-9a-f]{64})"\r?$', text, re.M).group(1)
    done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", RUN], input=data,
                          capture_output=True, env=env)
    if done.returncode != 0:
        sys.exit(f"the lock in {BAT.name} failed ({mode})")
    return done.stdout


def main() -> int:
    kept: dict[str, str] = {}
    left_out: set[str] = set()
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or not name or name.startswith("#"):
            continue
        if name not in KEYS:
            left_out.add(name)
        elif value:
            kept[name] = value  # a later line wins, as in free.settings()
    if not kept:
        sys.exit(f"{SOURCE.name} holds none of the keys the app reads")
    plain = "".join(f"{name}={value}\n" for name, value in kept.items()).encode("utf-8")
    lock("lock", plain)
    if lock("peek") != plain:
        sys.exit("the locked file does not open to what went in")
    target = re.search(r'^set "KEYS_FILE=([^"]+)"\r?$', BAT.read_text(encoding="ascii"), re.M).group(1)
    print(f"{len(kept)} settings locked into {target} and checked: {', '.join(kept)}")
    print(f"left out, since the app does not read them: {', '.join(sorted(left_out)) or 'nothing'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
