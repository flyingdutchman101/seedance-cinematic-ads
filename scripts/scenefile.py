"""Read a scene prompt file of the seedance-cinematic-ads skill.

A scene file has a short header (anything above the line "SCENE CONTEXT":
the title, the settings, which file is which reference) and a body. Only the
body is sent to the model. The body is a fixed list of blocks, each opened by
a heading in capitals on its own line.

This module only parses. The rules are in lint_prompt.py.
"""

from __future__ import annotations

import hashlib
import re

FIRST_BLOCK = "SCENE CONTEXT"
PLAIN_BLOCKS = [
    "SCENE CONTEXT", "ACTIVE REFERENCES", "LOCATION MAP", "DIALOGUE", "ACTING TASK",
    "PHYSICS", "LIGHTING", "AUDIO", "LOOK", "POSITIVE CONSTRAINTS",
]
# The order a scene body must follow. SEGMENTS stands for one "THE TAKE" block
# or "SEGMENT 1", "SEGMENT 2", ... in order. DIALOGUE may be left out of a
# scene in which nobody speaks.
ORDER = [
    "SCENE CONTEXT", "ACTIVE REFERENCES", "LOCATION MAP", "SEGMENTS", "DIALOGUE",
    "ACTING TASK", "PHYSICS", "LIGHTING", "AUDIO", "LOOK", "POSITIVE CONSTRAINTS",
]
OPTIONAL = {"DIALOGUE"}

_PLAIN = re.compile(r"^(%s|STYLE)\s*$" % "|".join(re.escape(b) for b in PLAIN_BLOCKS))
_TIMED = re.compile(r"^(SEGMENT (\d+)|THE TAKE)\s*·\s*(.*)$")
_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)")
_HEAD_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)\s*s\b")
# Everything the model may take as speech: straight and curly double quotes, low-high quotes, guillemets,
# curly single quotes, braces (Seedance's own form for a spoken line), and straight single quotes that
# are not apostrophes.
QUOTED = re.compile(
    r"\"([^\"\n]+)\"|“([^”\n]+)”|„([^“”\n]+)[“”]|«([^»\n]+)»|‘([^’\n]+)’|\{([^{}\n]+)\}|(?<!\w)'([^'\n]+)'(?!\w)")
REFERENCE = re.compile(r"@\s*image\s*(\d+)", re.I)
SLOT = re.compile(r"<[^<>\n]+>")


def normalise(text: str) -> str:
    """The text with Unix line ends and no byte-order mark."""
    return text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")


def is_scene(text: str) -> bool:
    return re.search(r"^%s\s*$" % FIRST_BLOCK, normalise(text), re.M) is not None


def split(text: str) -> tuple[str, str]:
    """(header, body). The body starts at the line "SCENE CONTEXT" and is what is sent."""
    text = normalise(text)
    found = re.search(r"^%s\s*$" % FIRST_BLOCK, text, re.M)
    if not found:
        return "", text.strip()
    return text[: found.start()].strip(), text[found.start():].strip()


def body_hash(text: str) -> str:
    """A fingerprint of the body, so a quote can be tied to the exact text it was given for."""
    return hashlib.sha256(split(text)[1].encode("utf-8")).hexdigest()


class Block:
    def __init__(self, name: str, heading: str, text: str, line: int):
        self.name = name          # "LIGHTING", "SEGMENT 2", "THE TAKE", ...
        self.heading = heading    # the full heading line
        self.text = text          # the lines under the heading
        self.line = line          # line number of the heading inside the body, from 1
        self.start = None         # seconds, for a timed block
        self.end = None

    @property
    def timed(self) -> bool:
        return self.name.startswith("SEGMENT") or self.name == "THE TAKE"


def blocks(text: str) -> list[Block]:
    """The blocks of the body, in the order they are written."""
    body = split(text)[1]
    out: list[Block] = []
    current: Block | None = None
    for number, line in enumerate(body.split("\n"), 1):
        stripped = line.strip()
        plain, timed = _PLAIN.match(stripped), _TIMED.match(stripped)
        if plain or timed:
            name = plain.group(1) if plain else timed.group(1)
            current = Block(name, stripped, "", number)
            if timed:
                span = _HEAD_RANGE.search(timed.group(3))
                if span:
                    current.start, current.end = float(span.group(1)), float(span.group(2))
            out.append(current)
        elif current is not None:
            current.text += line + "\n"
    for block in out:
        block.text = block.text.strip()
    return out


def block(text: str, name: str) -> Block | None:
    for found in blocks(text):
        if found.name == name:
            return found
    return None


def timed_blocks(text: str) -> list[Block]:
    return [b for b in blocks(text) if b.timed]


def duration(text: str) -> float | None:
    """The scene's length in seconds: where its last timed block ends."""
    timed = [b for b in timed_blocks(text) if b.end is not None]
    return timed[-1].end if timed else None


def cut_times(text: str) -> list[float]:
    """Where the written hard cuts fall: the start of every segment after the first."""
    return [b.start for b in timed_blocks(text)[1:] if b.start is not None]


def quoted(text: str) -> list[str]:
    return [next((part for part in groups if part), "").strip() for groups in QUOTED.findall(text)]


def dialogue_lines(text: str) -> list[str]:
    """Every spoken line: each quoted string of the DIALOGUE block."""
    found = block(text, "DIALOGUE")
    return quoted(found.text) if found else []


def _without_brackets(text: str) -> str:
    previous = None
    while previous != text:                         # nested notes too
        previous, text = text, re.sub(r"\([^()]*\)", " ", text)
    return text


def speaker_name(label) -> str:
    """A speaker label as a bare name in lower case: no bracketed note, no list marker, nothing after a
    comma or a spaced dash. "Tom (off-screen, 30s)", "- Tom" and "Tom, quietly" are all "tom"."""
    text = _without_brackets(label) if isinstance(label, str) else ""
    text = re.split(r"[.;…!?|]", text)[-1]           # a note that ended before the name began
    text = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", text)
    text = re.split(r"\s[—–-]\s|,", text)[0]
    return " ".join(text.split()).casefold()


def dialogue_script(text: str) -> list[tuple[str, str]]:
    """(speaker, line) for EVERY quoted string of the DIALOGUE block, in order. The speaker is the label
    that ends in a colon directly before the quote. A further quote on the same row with no label of its
    own belongs to the same speaker. A quote with no label before it on its row gets the speaker "",
    which no approved line has, so it can never pass as approved."""
    found = block(text, "DIALOGUE")
    out: list[tuple[str, str]] = []
    if not found:
        return out
    for row in found.text.split("\n"):
        speaker, at = "", 0
        for match in QUOTED.finditer(row):
            label = re.search(r"([^:]*):\s*$", _without_brackets(row[at:match.start()]))
            if label:
                speaker = speaker_name(label.group(1))
            line = next((part for part in match.groups() if part), "").strip()
            out.append((speaker, line))
            at = match.end()
    return out


def references(text: str) -> tuple[list[int], list[int]]:
    """(declared, used): reference numbers declared at the start of a line under
    ACTIVE REFERENCES, and every number used anywhere in the body."""
    body = split(text)[1]
    found = block(text, "ACTIVE REFERENCES")
    declared = [int(n) for n in re.findall(r"^\s*@\s*image\s*(\d+)\b", found.text, re.M | re.I)] if found else []
    used = sorted({int(n) for n in REFERENCE.findall(body)})
    return declared, used


def reference_lines(text: str) -> dict[int, str]:
    """The declaration line of each reference."""
    found = block(text, "ACTIVE REFERENCES")
    out: dict[int, str] = {}
    if found:
        for line in found.text.split("\n"):
            start = re.match(r"@\s*image\s*(\d+)\b", line.strip(), re.I)
            if start:
                out[int(start.group(1))] = line.strip()
    return out


def ranges(text: str) -> list[tuple[float, float, int]]:
    """Every "a–b" time range in a piece of text, with where it starts."""
    return [(float(m.group(1)), float(m.group(2)), m.start()) for m in _RANGE.finditer(text)]


def spoken_words(line: str) -> int:
    """Words as they are said: "three-point-eight" and "P-B-X" count three each."""
    return len([w for w in re.split(r"[\s\-–—…]+", re.sub(r"[^\w\s\-–—…']", "", line)) if w])
