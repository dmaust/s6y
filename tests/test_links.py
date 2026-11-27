"""The link format. The known answers are from s6y.io's own code: a link made
here opens there, and the other way."""

import shutil
import subprocess
from pathlib import Path

import pytest

from s6y import links

TEXT = "Total revenues increased 7.8% to $402.1 billion in 2025.\nNet income “rose” — a 😀 year."
JS = Path(__file__).parent.parent / "js" / "passage-links.js"


def test_the_checksum_is_the_sites():
    # /quote answered #a=663y,m,2azyyv for "Total revenues increased" in a report.
    assert links.checksum("Totalrevenuesincreased") == "2azyyv"
    assert links.base36(22) == "m" and links.base36(0) == "0"
    # Characters outside the basic plane count as two, as JavaScript counts them.
    odd = links.squeeze("Revenue “rose” 7.8% — to $1.2 billion 😀 in 2026.")
    assert links.checksum(odd) == "ny406p" and links.units(odd) == 40


def test_a_quotation_is_found_whatever_its_spacing_and_its_quotation_marks():
    found = links.find(TEXT, "revenues  increased\n7.8%")
    assert (found.start, found.length) == (5, 21)
    assert found.sum == links.checksum("revenuesincreased7.8%")
    assert links.words(TEXT, found) == "revenues increased 7.8%"
    # Plain marks and a hyphen for the typeset ones; the checksum is of the document's.
    typed = links.find(TEXT, 'income "rose" - a')
    assert links.words(TEXT, typed) == "income “rose” — a"
    assert typed.sum == links.checksum("income“rose”—a")
    # Nothing else is forgiven.
    assert links.find(TEXT, "revenues grew 7.8%") is None
    assert links.find(TEXT, "") is None and links.find(TEXT, "   ") is None
    assert links.count(TEXT + TEXT, "Total revenues") == 2


def test_positions_count_as_javascript_counts():
    after = links.find(TEXT, "year.")
    before = links.squeeze(TEXT).index("year.")
    assert after.start == before + 1, "the face before it is two code units"
    assert links.words(TEXT, after) == "year."
    assert links.words(TEXT, links.find(TEXT, "a 😀 year")) == "a 😀 year"


def test_passages_are_written_into_an_address_and_read_back():
    first = links.find(TEXT, "Total revenues increased", note="up, year on year")
    second = links.find(TEXT, "Net income")
    fragment = links.encode([second, first])
    assert (
        fragment
        == f"#a=0,m,2azyyv,up%2C%20year%20on%20year;{links.base36(second.start)},9,{second.sum}"
    )
    assert links.decode(fragment) == [first, second]
    assert links.decode("https://example.test/doc" + fragment) == [first, second]
    assert links.encode([]) == "" and links.decode("#nothing") == []
    # What can't be read is left out; a mangled note is dropped and its passage kept.
    assert links.decode("#a=zz;0,m;-1,m,x;0,m,2azyyv,%E0%A4%A") == [links.Passage(0, 22, "2azyyv")]


def test_a_passage_is_found_again_when_the_document_has_changed():
    passage = links.find(TEXT, "Net income")
    longer = "A new opening paragraph. " + TEXT
    moved = links.locate(longer, passage)
    assert moved.start == passage.start + links.units(links.squeeze("A new opening paragraph."))
    assert links.words(longer, passage) == "Net income"
    assert links.locate(TEXT, passage) is passage
    # A passage the document no longer has is known to be gone.
    assert links.locate("Net loss “rose”.", passage) is None
    assert links.words("Net loss", passage) is None
    # The nearest, where the words are there more than once.
    twice = TEXT + " " + TEXT
    late = links.Passage(passage.start + links.units(links.squeeze(TEXT)) - 3, 9, passage.sum)
    assert links.locate(twice, late).start == passage.start + links.units(links.squeeze(TEXT))


def test_an_address_can_ask_for_a_passage_by_its_words():
    assert links.quoting(["Total revenues increased"]) == "#q=Total%20revenues%20increased"
    asked = links.quoting(["rose 7.8% to", "Net income"], ["", "a note & more"])
    assert asked == "#q=rose%207.8%25%20to&q=Net%20income&n=a%20note%20%26%20more"
    assert links.quoting([]) == ""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_module_agrees():
    """The JavaScript and the Python give the same link for the same text, and
    each reads the other's."""
    script = f"""
      import * as links from {str(JS)!r};
      const text = {TEXT!r};
      const squeezed = links.squeeze(text);
      const found = [links.find(squeezed, 'Total revenues increased', 'up, year on year'),
                     links.find(squeezed, 'income "rose" - a'), links.find(squeezed, 'a 😀 year')];
      const moved = links.locate(links.squeeze('A new opening paragraph. ' + text), found[1]);
      console.log(JSON.stringify({{
        fragment: links.encode(found), sum: links.checksum('Totalrevenuesincreased'),
        read: links.decode({links.encode([links.find(TEXT, "Net income")])!r}),
        moved: moved.start, gone: links.locate(links.squeeze('Net loss'), found[1]),
        missing: links.find(squeezed, 'revenues grew'),
        asked: links.quoted('#q=Total+revenues+increased&n=a+note&q=Net%2Bincome'),
        typed: links.quoted('#q=rose%207.8%%20to&n=a+b'),
      }}));
    """
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    import json

    answer = json.loads(ran.stdout)
    ours = [
        links.find(TEXT, "Total revenues increased", note="up, year on year"),
        links.find(TEXT, 'income "rose" - a'),
        links.find(TEXT, "a 😀 year"),
    ]
    assert answer["fragment"] == links.encode(ours)
    assert answer["sum"] == "2azyyv"
    net = links.find(TEXT, "Net income")
    assert answer["read"] == [{"start": net.start, "length": 9, "sum": net.sum, "note": ""}]
    assert answer["moved"] == links.locate("A new opening paragraph. " + TEXT, ours[1]).start
    assert answer["gone"] is None and answer["missing"] is None
    # A space written "+" is read as one only in an address with no "%20" in it.
    assert answer["asked"] == [
        {"words": "Total revenues increased", "note": "a note"},
        {"words": "Net+income", "note": ""},
    ]
    assert answer["typed"] == [{"words": "rose 7.8% to", "note": "a+b"}]
