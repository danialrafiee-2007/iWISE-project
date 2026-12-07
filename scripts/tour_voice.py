r"""Put a recorded voice on a step of the site tour, word by word (D-275; by the step's id since D-354).

A step is named by its id in STEPS in js/ui.js ("welcome", "rail", "map", ...). The recording must say the step's
English words (`html.tour.<id>.b` in js/i18n.js), with or without the step's title (`html.tour.<id>.t`) before them.
The tool reads it with the project's own speech model (TG_AUDIO, offline), finds when each word is said, checks that
what is heard is the step's text, copies the recording into the site (static_html/tour/<id>.mp3, byte for byte) and
writes the words with their times to static_html/tour/voice.json, which the tour reads to frame each word as it is
spoken; a title said before the words is timed too, and framed in its turn.

    .venv\Scripts\python.exe scripts\tour_voice.py welcome "E:\tour\01.mp3"
    .venv\Scripts\python.exe scripts\tour_voice.py --remove welcome
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
I18N = STATIC / "js" / "i18n.js"
TOUR = STATIC / "tour"
VOICE = TOUR / "voice.json"
SUFFIXES = {".mp3"}
# Below this share of the text's letters heard in the recording, the recording is taken not to say the step's text.
MIN_MATCH = 0.9
UI = STATIC / "js" / "ui.js"


def step_ids() -> list[str]:
    """The tour's steps, in order: the ids in STEPS in js/ui.js (D-315, D-317; a voice is kept by id since D-354)."""
    script = UI.read_text(encoding="utf-8")
    steps = script[script.index("const STEPS = ["):script.index("].map((step) =>")]
    return re.findall(r'\{ id: "([A-Za-z]+)"', steps)


def step_text(step: str, part: str = "b") -> str:
    """The step's English words (part "b") or title (part "t"): the first `html.tour.<id>.b` / `.t` in i18n.js, whose
    first block is English."""
    match = re.search(rf'"html\.tour\.{re.escape(step)}\.{part}"\s*:\s*"((?:\\.|[^"\\])*)"', I18N.read_text(encoding="utf-8"))
    if not match:
        raise SystemExit(f"ERROR: step {step} has no English html.tour.{step}.{part} in js/i18n.js")
    return json.loads(f'"{match.group(1)}"')


def text_words(text: str) -> list[str]:
    """The words as shown, a dash kept with the word before it ("Guardian—an" is "Guardian—" and "an")."""
    words: list[str] = []
    for token in text.split():
        words.extend(piece for piece in re.split(r"(?<=[—–])", token) if piece)
    return words


def letters(word: str) -> str:
    return "".join(ch for ch in word.lower() if ch.isalnum())


def heard_words(audio: Path) -> tuple[list[tuple[str, float, float]], float]:
    """The words the speech model (TG_AUDIO, called M1 when this was written) hears, each with its start and end in
    seconds, and the recording's length."""
    sys.path.insert(0, str(ROOT / "src"))
    from truth_guardian.media import speech

    samples = speech.decode(audio)

    def hear(start: float) -> list[tuple[str, float, float]]:
        segments, _ = speech.model().transcribe(samples[int(start * speech.SAMPLE_RATE):], language="en",
                                                word_timestamps=True, beam_size=5, vad_filter=False,
                                                condition_on_previous_text=False)
        return [(w.word.strip(), start + float(w.start), start + float(w.end)) for segment in segments for w in (segment.words or [])]

    words = hear(0.0)
    # M1 may stop before the recording does (step 24 was heard up to its title only, then up to its last sentence):
    # where at least a second of speech is left after the last word heard, it is heard again from there, at most five
    # times. Every recording before step 24 was heard to within 0.4 s of its speech's end.
    last = speech_end(samples, speech.SAMPLE_RATE)
    for _ in range(5):
        start = words[-1][2] if words else 0.0
        if start >= last - 1.0:
            break
        more = hear(start)
        if not more:
            break
        words += more
    return words, len(samples) / speech.SAMPLE_RATE


def speech_end(samples, rate: int) -> float:
    """Where the recording's speech ends: the end of its last 50 ms that is at least a tenth as loud as its loud parts."""
    import numpy as np

    frame = int(0.05 * rate)
    loud = np.array([np.sqrt(np.mean(samples[i:i + frame] ** 2)) for i in range(0, len(samples) - frame + 1, frame)])
    if not len(loud):
        return 0.0
    said = np.nonzero(loud >= 0.1 * np.percentile(loud, 95))[0]
    return float((said[-1] + 1) * 0.05) if len(said) else 0.0


def align(shown: list[str], heard: list[tuple[str, float, float]]) -> tuple[list[tuple[float, float]], float]:
    """Each shown word's start and end: the heard words its letters match, letter by letter (so "AI-powered" heard as
    "AI powered" is one word); a word with no letters heard takes the time between its neighbours."""
    a, owner_a = [], []
    for i, word in enumerate(shown):
        for ch in letters(word):
            a.append(ch)
            owner_a.append(i)
    b, owner_b = [], []
    for j, (word, _, _) in enumerate(heard):
        for ch in letters(word):
            b.append(ch)
            owner_b.append(j)
    matched: dict[int, set[int]] = {}
    count = 0
    for block in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(block.size):
            matched.setdefault(owner_a[block.a + k], set()).add(owner_b[block.b + k])
            count += 1
    times: list[tuple[float, float] | None] = []
    for i in range(len(shown)):
        js = matched.get(i)
        times.append((min(heard[j][1] for j in js), max(heard[j][2] for j in js)) if js else None)
    for i, t in enumerate(times):
        if t is None:
            before = next((times[k][1] for k in range(i - 1, -1, -1) if times[k]), 0.0)
            after = next((times[k][0] for k in range(i + 1, len(times)) if times[k]), before)
            times[i] = (before, max(before, after))
    # Times only move forward, so a word never lights before the one before it.
    fixed: list[tuple[float, float]] = []
    last = 0.0
    for start, end in times:  # type: ignore[misc]
        start = max(start, last)
        end = max(end, start)
        fixed.append((round(start, 3), round(end, 3)))
        last = start
    return fixed, count / max(1, len(a))


def said_title(step: str, heard: list[tuple[str, float, float]], first: float) -> tuple[list[str], list[tuple[float, float]]]:
    """The step's title and its words' times when the recording says it before the step's words (what is heard before
    the first word, at least MIN_MATCH of the title's letters); else nothing, and only the words are framed."""
    title = text_words(step_text(step, "t"))
    before = [h for h in heard if h[2] <= first + 0.05]
    if not before:
        return [], []
    times, share = align(title, before)
    print(f"Letters of the step's title heard before its words: {share:.1%}")
    if share < MIN_MATCH:
        return [], []
    # The title's words end before the step's first word begins.
    return title, [(min(start, first), min(end, first)) for start, end in times]


def title_alone(step: str, audio: Path, heard: list[tuple[str, float, float]], times: list[tuple[float, float]]
                ) -> tuple[list[str], list[tuple[float, float]], list[tuple[float, float]]]:
    """A title whose first words M1 heard as one with the next word (step 22: "Team." and a pause heard as a long
    "The"; step 23: "About." and a pause heard as a long "How"): the speech before the recording's first pause (0.3 s of
    near silence, in its first 4 s) is heard again on its own, and with what is heard after the pause and before the
    step's first word, where that is the title, the title takes its times and the step's words begin after the pause.
    Else nothing changes."""
    import numpy as np

    sys.path.insert(0, str(ROOT / "src"))
    from truth_guardian.media import speech

    title = text_words(step_text(step, "t"))
    samples = speech.decode(audio)
    frame = int(0.05 * speech.SAMPLE_RATE)
    loud = np.array([np.sqrt(np.mean(samples[i:i + frame] ** 2)) for i in range(0, min(len(samples), 4 * speech.SAMPLE_RATE), frame)])
    if not len(loud):
        return [], [], times
    said = loud >= 0.1 * np.percentile(loud, 95)
    first = int(np.argmax(said)) if said.any() else len(said)
    for at in range(first, len(said) - 6):
        if not said[at:at + 6].any():
            back = at + 6 + int(np.argmax(said[at + 6:])) if said[at + 6:].any() else None
            break
    else:
        return [], [], times
    if back is None:
        return [], [], times
    end, resume = at * 0.05, back * 0.05
    # Only one of the step's words may be heard before the pause, the one the title was taken into: where more are, the
    # speech before it is the step's own words (step 1 begins with its title's words), not the title.
    if sum(start < end for start, _ in times) > 1:
        return [], [], times
    segments, _ = speech.model().transcribe(samples[:int(end * speech.SAMPLE_RATE) + frame], language="en",
                                            word_timestamps=True, beam_size=5, vad_filter=False,
                                            condition_on_previous_text=False)
    lead = [(w.word.strip(), min(float(w.start), end), min(float(w.end), end)) for segment in segments for w in (segment.words or [])]
    if not lead:
        return [], [], times
    words = [(max(start, resume), max(stop, resume)) for start, stop in times]
    # What M1 heard after the pause and before the step's first word is the rest of the title, if any.
    rest = [(word, max(start, resume), max(stop, resume)) for word, start, stop in heard if resume < stop <= words[0][0] + 0.05]
    title_times, share = align(title, lead + rest)
    print(f"Letters of the step's title heard with the speech before the first pause ({end:.2f} s) alone: {share:.1%}")
    if share < MIN_MATCH:
        return [], [], times
    return title, [(min(start, words[0][0]), min(stop, words[0][0])) for start, stop in title_times], words


def load() -> dict:
    return json.loads(VOICE.read_text(encoding="utf-8")) if VOICE.exists() else {"version": 2, "steps": {}}


def save(data: dict) -> None:
    TOUR.mkdir(parents=True, exist_ok=True)
    order = step_ids()
    data["steps"] = dict(sorted(data["steps"].items(), key=lambda item: order.index(item[0]) if item[0] in order else len(order)))
    text = json.dumps(data, ensure_ascii=False, indent=1)
    # One word to a line: ["word", start, end].
    text = re.sub(r'\[\n\s+("(?:\\.|[^"\\])*"),\n\s+([\d.]+),\n\s+([\d.]+)\n\s+\]', r"[\1, \2, \3]", text)
    with VOICE.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text + "\n")


def add(step: str, audio: Path) -> None:
    if audio.suffix.lower() not in SUFFIXES:
        raise SystemExit(f"ERROR: the recording must be an .mp3 file, got {audio.name}")
    if not audio.is_file():
        raise SystemExit(f"ERROR: no file {audio}")
    text = step_text(step)
    shown = text_words(text)
    print(f"Step {step}: {len(shown)} words. Reading {audio.name} with TG_AUDIO (offline)...")
    heard, seconds = heard_words(audio)
    times, share = align(shown, heard)
    print(f"Heard: {' '.join(w for w, _, _ in heard)}")
    print(f"Letters of the step's text heard in the recording: {share:.1%} (at least {MIN_MATCH:.0%} needed)")
    if share < MIN_MATCH:
        raise SystemExit("ERROR: the recording does not say the step's text; nothing was changed.")
    title_words, title_times = said_title(step, heard, times[0][0])
    if not title_words:
        title_words, title_times, times = title_alone(step, audio, heard, times)
    digest = hashlib.sha256(audio.read_bytes()).hexdigest()[:10]
    name = f"{step}.mp3"
    TOUR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(audio, TOUR / name)
    data = load()
    entry = {
        "audio": f"/tour/{name}?h={digest}",
        "lang": "en",
        "seconds": round(seconds, 3),
        "match": round(share, 3),
    }
    if title_words:
        entry["title"] = [[word, start, end] for word, (start, end) in zip(title_words, title_times)]
    entry["words"] = [[word, start, end] for word, (start, end) in zip(shown, times)]
    data["steps"][step] = entry
    save(data)
    for word, (start, end) in zip(title_words + shown, title_times + times):
        print(f"  {start:6.2f} - {end:6.2f}  {word}")
    print(f"Done: {TOUR / name} and {VOICE.name} ({seconds:.1f} s). Raise ?v= in index.html so browsers take the new files.")


def remove(step: str) -> None:
    data = load()
    data["steps"].pop(step, None)
    save(data)
    (TOUR / f"{step}.mp3").unlink(missing_ok=True)
    print(f"Step {step} has no voice now.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Put a recorded voice on a step of the site tour, word by word.")
    parser.add_argument("step", help="the tour step's id, as in STEPS in js/ui.js (welcome, rail, map, ...)")
    parser.add_argument("audio", nargs="?", type=Path, help="the .mp3 recording of the step's English words")
    parser.add_argument("--remove", action="store_true", help="take the step's voice away")
    args = parser.parse_args()
    if args.step not in step_ids():
        raise SystemExit(f"ERROR: the step must be one of: {', '.join(step_ids())}")
    if args.remove:
        remove(args.step)
    elif args.audio is None:
        raise SystemExit("ERROR: name the recording, or use --remove")
    else:
        add(args.step, args.audio)


if __name__ == "__main__":
    main()
