"""D-433: each question card of Check an answer wears a picture of what the question is about. The pictures lie in the site,
so nothing is fetched while the app runs, and each one's author, licence and page are told."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "truth_guardian" / "web" / "static_html"
CARDS = STATIC / "cards"
FREE = re.compile(r"CC0|Public domain|CC[ -]BY(-SA)?[ -]\d|Copyrighted free use")


def listed():
    """{picture: [author, licence, page, answers]} of js/pictures.js."""
    code = (STATIC / "js" / "pictures.js").read_text(encoding="utf-8")
    return {name: json.loads(rest) for name, rest in re.findall(r'^    "([\w-]+)": (\[.*\]),$', code, flags=re.M)}


def test_every_picture_of_the_list_lies_in_the_site_small_and_no_other_does():
    pictures = listed()
    assert len(pictures) > 200 and {p.stem for p in CARDS.glob("*.webp")} == set(pictures)
    for path in CARDS.glob("*.webp"):
        assert path.read_bytes()[8:12] == b"WEBP" and path.stat().st_size < 60_000, path.name


def test_every_picture_is_free_to_use_and_names_its_author_licence_and_page():
    told = (CARDS / "CREDITS.md").read_text(encoding="utf-8")
    for name, (author, licence, page, _) in listed().items():
        assert author and FREE.match(licence) and page, name
        row = next(line for line in told.splitlines() if line.startswith(f"| `{name}.webp` |"))
        assert licence in row and re.search(r"https://(commons\.wikimedia|en\.wikipedia)\.org/wiki/File:", row), name
    assert "cards/CREDITS.md" in (ROOT / "docs" / "CREDITS.md").read_text(encoding="utf-8")


def test_each_of_the_twenty_tricks_wears_its_own_picture():
    """D-437: the cards of Fool the Guardian too, with the author and licence under the pile."""
    fool, deck = ((STATIC / "js" / f"{name}.js").read_text(encoding="utf-8") for name in ("fool", "deck"))
    kinds = re.findall(r'"(\w+)"', re.search(r"const KINDS = \[(.*?)\]", fool, flags=re.S)[1])
    worn = {name: answers for name, (*_, answers) in listed().items() if name.startswith("trick-")}
    assert len(kinds) == 20 and worn == {f"trick-{k}": f"trick-{k}" for k in kinds}
    assert "TGPictures?.of(`trick-${k}`)" in fool and '<img class="tk-pic" src="${esc(c.picture.src)}" alt=""' in deck


def test_no_answer_wears_two_pictures():
    worn = [answer for *_, answers in listed().values() for answer in answers.split()]
    assert len(worn) == len(set(worn)) > 2000


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_the_ready_made_examples_wear_the_picture_chosen_for_them():
    ids = ["semi-final", "photosynthesis", "ragtruth-12051", "halueval-dialogue-6865-grounded", "no-such-answer"]
    script = Path(__file__).with_name("diagram_page.js")
    done = subprocess.run(["node", str(script), str(STATIC / "js"), "en", f"{json.dumps(ids)}.map((id) => TGPictures.of(id))"], capture_output=True, encoding="utf-8", timeout=60)
    found = json.loads(done.stdout)
    assert [p and p["src"] for p in found] == ["/cards/mineirao.webp", "/cards/photosynthesis.webp", "/cards/boxplot.webp", "/cards/notredame.webp", None]
    assert all(re.match(r"https://(commons\.wikimedia|en\.wikipedia)\.org/wiki/File:\S+$", p["page"]) for p in found if p)


def test_the_card_keeps_all_its_words_and_the_picture_is_silent_for_a_screen_reader():
    deck = (STATIC / "js" / "deck.js").read_text(encoding="utf-8")
    assert '<img class="ex-pic" src="${esc(c.picture.src)}" alt=""' in deck and 'loading="lazy"' in deck
    for part in ('<span class="ex-body">${c.html}</span>', "ex-credit", "opts.credit(shown)"):
        assert part in deck, part
    assert (STATIC / "js" / "i18n.js").read_text(encoding="utf-8").count('"html.deck.credit":') == 7
