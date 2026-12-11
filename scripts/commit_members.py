"""Every commit on the branch, listed under the team member whose part of the project it belongs to (D-382).

Each commit's author is the member whose part it is, by the team's split (D-288); a commit that spans two parts names
the other member in a `Co-authored-by:` line. This script reads that from git and writes, into docs/AI_USAGE.md
between its two markers, one list per member, a commit with a co-author under both. Run it before each commit, so the
lists reach the commit before:
    uv run python scripts/commit_members.py [REF]      (REF: default HEAD)
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USAGE = ROOT / "docs" / "AI_USAGE.md"
REPO = "https://github.com/danialrafiee-2007/iWISE-project/commit/"
START, END = "<!-- commits-by-member:start -->", "<!-- commits-by-member:end -->"
MEMBERS = ("Danial Rafiee", "Mojdeh Ghazvinian", "Sepehr Kakoli", "Majid Rafiee")


def member(name: str) -> str:
    """The team member a git name or a Co-authored-by value stands for."""
    for key, m in (("anial", "Danial Rafiee"), ("Mojdeh", "Mojdeh Ghazvinian"), ("Sepehr", "Sepehr Kakoli"),
                   ("Majid", "Majid Rafiee")):
        if key in name:
            return m
    return name


def commits(ref: str) -> list[dict]:
    fmt = "%H%x1f%ad%x1f%an%x1f%s%x1f%(trailers:key=Co-authored-by,valueonly,separator=%x1d)%x1e"
    raw = subprocess.run(["git", "log", ref, "--reverse", f"--format={fmt}", "--date=short"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    out = []
    for record in raw.strip("\x1e\n").split("\x1e"):
        full, date, author, subject, co = [x.strip() for x in record.split("\x1f")]
        co_members = [member(c) for c in co.split("\x1d") if c.strip()]
        out.append({"hash": full, "date": date, "author": member(author), "co": co_members, "subject": subject})
    return out


def block(ref: str) -> str:
    found = commits(ref)
    listed = {m: [] for m in MEMBERS}
    for c in found:
        for m in [c["author"], *c["co"]]:
            listed.setdefault(m, []).append(c)
    first, last = found[0], found[-1]
    lines = [
        START,
        "### Each commit by member (D-382)",
        "",
        f"Every commit on `main`, from the first (`{first['hash'][:7]}`, {first['date']}) to `{last['hash'][:7]}`"
        f" ({last['date']}), {len(found)} in all, under the member whose part of the project it belongs to. Each commit's"
        " author is that member, by the team's split (D-288); a commit that spans two parts names the other member in a"
        " `Co-authored-by:` line and is listed under both. `scripts/commit_members.py` writes these lists from git.",
        "",
    ]
    for m, items in listed.items():
        own = sum(1 for c in items if c["author"] == m)
        lines += [f"<details><summary><b>{m}</b>: {len(items)} commits ({own} as author,"
                  f" {len(items) - own} as co-author)</summary>", "",
                  "| Commit | Date | Author | Co-author | What it did |", "|---|---|---|---|---|"]
        for c in items:
            subject = c["subject"].replace("|", "\\|")
            lines.append(f"| [`{c['hash'][:7]}`]({REPO}{c['hash']}) | {c['date']} | {c['author']} |"
                         f" {', '.join(c['co'])} | {subject} |")
        lines += ["", "</details>", ""]
    lines.append(END)
    return "\n".join(lines)


def main() -> None:
    ref = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
    text = USAGE.read_text(encoding="utf-8")
    new = block(ref)
    if START in text:
        head, rest = text.split(START, 1)
        text = head + new + rest.split(END, 1)[1]
    else:
        at = text.index("## Known limitations and risks of AI-generated parts")
        text = text[:at] + new + "\n\n" + text[at:]
    USAGE.write_text(text, encoding="utf-8", newline="\n")
    counts = re.findall(r"<summary><b>([^<]+)</b>: (\d+) commits \((\d+) as author", new)
    print(f"{USAGE.relative_to(ROOT).as_posix()}: lists written up to {ref}:",
          ", ".join(f"{m} {n} ({a} as author)" for m, n, a in counts))


if __name__ == "__main__":
    main()
