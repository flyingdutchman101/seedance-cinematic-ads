"""Check prompts against the rules of the seedance-cinematic-ads skill.

Usage:
    python lint_prompt.py [--look LOOK.txt] [--references N] <file> [<file> ...]
    python lint_prompt.py -            (read one prompt from standard input)

Two kinds of prompt are checked, and the kind is read from the text:

  scene   A reference-based scene of 4 to 30 seconds. The file has the line
          "SCENE CONTEXT"; everything above it is a header that is not sent.
          --look names the film's look file: the scene's LOOK block must be
          that text exactly. --references is how many reference images the
          scene is sent with.
  clip    A five-second, text-only clip. A file may hold several, each in a
          fenced block opened with ```text.

Exit status is 1 when any prompt has an ERROR, otherwise 0. A WARN is a
heuristic: read it, then fix it or know why it stands.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenefile  # noqa: E402

CLIP_SECONDS = 5

# Words that decide nothing. Each stands in for a detail the writer left out.
PLACEHOLDER_WORDS = [
    "cinematic", "epic", "stunning", "masterpiece", "beautiful", "gorgeous",
    "breathtaking", "amazing", "awesome", "perfect", "flawless", "attractive",
    "mesmerizing", "award-winning", "hyperrealistic", "hyper-realistic",
    "hyper-detailed", "ultra-detailed", "high quality", "professional quality",
    "dynamic camera", "dramatic lighting", "intense moment", "4k", "8k",
    "radiant", "pristine", "immaculate", "symmetrical", "smooth skin", "porcelain",
    "airbrushed", "professional model", "sleek", "polished",
]

# Intense emotion words that ByteDance documents as a trigger for glowing eyes.
OVERHEATED_WORDS = ["fanatical", "extremely shocked", "ecstatic", "enraged", "terrified"]

CAMERA_MOVES = {
    "push-in": r"\bpush(?:es|ing)?[- ]in\b|\bdolly[- ]in\b",
    "pull-back": r"\bpull(?:s|ing)?[- ]?(?:back|out|away)\b|\bdolly[- ]out\b",
    "pan": r"\bwhip[- ]pan\b|\bcamera pans\b|\bpans?\s+(?:left|right|across|up|down)\b|\bpanning\b",
    "tilt": r"\btilts?\s+(?:up|down)\b",
    "orbit": r"\borbit(?:s|ing)?\b|\barcs?\s+around\b",
    "track": r"\btrack(?:s|ing)\b|\bfollow shot\b|\bdolly (?:left|right)\b",
    "crane": r"\bcrane\b",
    "zoom": r"\bzoom(?:s|ing)?\b",
}

LIGHT_WORDS = (
    r"\b(?:light|lamp|sun|sunlight|sunbeam|window|neon|candle|backlight|backlit|"
    r"moonlight|headlights?|streetlamp|fluorescent|glow|firelight|daylight|dusk|dawn)\b"
)
FINAL_FRAME = r"final frame|last frame|end state|ends? on\b|hold(?:s|ing)? on\b"
TIME_RANGE = r"\[?\b(\d+(?:[.,]\d+)?)\s*s?\s*[-–—]\s*(\d+(?:[.,]\d+)?)\s*s\b\]?"
REFERENCES = r"@\s*(?:image|img|video|audio)\s*\d*|\b(?:image|video|audio)\s*\d+\b"
SETTINGS = r"--\w+|\b(?:480|720|1080|2160)p\b|\b\d+\s*:\s*\d+\b(?!\s*s)|\b\d+\s*fps\b"
FIXED_LINES = r"(?:audio policy|look|palette|light|camera|world)\s*:"
MUSIC_POLICY = r"\bno (?:background )?music\b|\bno bgm\b|\bmusic\s*:|\bbackground music\b"
# Describing what came before the clip gets it rendered (finding F5).
PRECEDES = r"\bcuts? (?:from|out of)\b|\bsmash cut out of\b|\bfollowing the previous\b|\bafter the previous\b|\bprevious (?:shot|clip|scene)\b"
HIDDEN = re.compile(r"[\u0000-\u0008\u000B-\u001F\u007F-\u009F\u00AD\u200B-\u200F\u2028-\u202E\u2060-\u206F\uFEFF]")

# ---- scene prompts ----
MIN_SECONDS, MAX_SECONDS = 4, 30
MAX_REFERENCES = 4
MAX_BYTES = 16000           # what the DSHProxy command line accepts
LONGEST_SENT = 10000        # the longest scene prompt that has been run so far (findings F21)
SHORT_SEGMENT = 2.0
FAST_LINE = 4.5             # spoken words per second
# Verbs that ask for nothing to happen. Seedance renders them as a still frame.
STALL = (
    r"\b(?:holds(?!\s+(?:the|a|an|his|her|its|their|it|him|them|up|out|onto|on|open)\b)|hold there|waits|waiting|stares|pauses|hangs|"
    r"freezes|frozen|motionless|dead air|stands still|sits still|holds still|stays still|keeps still)\b"
)
# A light source that is described and said to be unseen has been drawn anyway (finding F17).
SOURCE = r"(?:windows?|lamps?|ceiling panels?|panels?|sun|skylights?|light source|softbox)"
UNSEEN = r"(?:out of (?:frame|shot)|off[- ]?frame|off[- ]?screen|never seen|not seen|unseen|not in frame|outside the frame)"
UNSEEN_SOURCE = r"\b%s\b[^.\n]{0,80}\b%s\b|\b%s\b[^.\n]{0,80}\b%s\b" % (SOURCE, UNSEEN, UNSEEN, SOURCE)
LIGHT_SIDE = r"frame[- ](?:left|right)|from (?:the |her |his |their )?(?:left|right)|from above|from below|from behind|from in front|behind (?:him|her|them)|in front of"
SCREEN_RULE = r"never (?:in frame|visible|seen)|not visible|faces? (?:away|him|her|them)|back of (?:its|the) lid|screen (?:is )?(?:out of frame|below frame)|below (?:the )?(?:bottom edge of )?frame"


def split_prompts(text: str) -> list[str]:
    blocks = re.findall(r"^```text[ \t]*\r?\n(.*?)^```", text, flags=re.S | re.M)
    return [b.strip() for b in blocks] if blocks else [text.strip()]


def find_word(word: str, text: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.I) is not None


def check_clip(prompt: str) -> list[tuple[str, str, str]]:
    """Return (level, code, message) for every problem found in one text-only clip prompt."""
    out: list[tuple[str, str, str]] = []
    lower = prompt.lower()

    for word in PLACEHOLDER_WORDS:
        if find_word(word, prompt):
            out.append(("ERROR", "placeholder-word",
                        f'"{word}" decides nothing; write the detail it stands for'))

    if re.search(REFERENCES, prompt, re.I):
        out.append(("ERROR", "reference", "this is a text-only clip; remove image, video and audio references, or write it as a scene"))

    if not re.search(FINAL_FRAME, lower):
        out.append(("ERROR", "no-final-frame", 'name what the clip ends on, e.g. "Final frame: ..."'))

    if "subtitle" not in lower:
        out.append(("ERROR", "no-subtitle-ban", 'add "No subtitles"; every word is added in the edit'))

    ranges = [(float(a.replace(",", ".")), float(b.replace(",", ".")))
              for a, b in re.findall(TIME_RANGE, prompt)]
    if ranges:
        if any(v != int(v) for pair in ranges for v in pair):
            out.append(("ERROR", "fractional-time", "Seedance 2.5 reads whole seconds; use 0-3s, 3-5s"))
        starts_ok = ranges[0][0] == 0 and ranges[-1][1] == CLIP_SECONDS
        joined = all(ranges[i][1] == ranges[i + 1][0] for i in range(len(ranges) - 1))
        if not (starts_ok and joined):
            out.append(("ERROR", "timeline", f"time ranges must run from 0 to {CLIP_SECONDS} s with no gap or overlap"))
        if len(ranges) > 2:
            out.append(("WARN", "many-beats", f"{len(ranges)} time ranges; a film clip holds one shot or two beats"))

    moves = [name for name, pattern in CAMERA_MOVES.items() if re.search(pattern, lower)]
    if len(moves) > max(1, len(ranges)):
        out.append(("WARN", "camera-moves", "several camera moves named (" + ", ".join(moves) + "); one per shot"))

    if not re.search(LIGHT_WORDS, lower):
        out.append(("WARN", "no-light", "no light source named"))

    if not re.search(r"\b(?:audio|sound)\b", lower):
        out.append(("WARN", "no-sound", "no sound described; add an Audio line"))

    if not re.search(MUSIC_POLICY, lower):
        out.append(("WARN", "no-music-policy", 'say whether the clip has music; default is "No music"'))

    if re.search(SETTINGS, prompt, re.I):
        out.append(("WARN", "settings", "duration, ratio, resolution and frame rate are set by the route, not the prompt"))

    if re.search(PRECEDES, lower):
        out.append(("WARN", "precedes-clip", "describes what comes before the clip; that gets rendered (F5). Describe only what is inside it"))

    if re.search(r"\bslow[- ]motion\b", lower) and not re.search(r"\bno slow[- ]motion\b", lower):
        out.append(("WARN", "slow-motion", "asks for slow motion; clips play at real time and are trimmed in the edit"))

    for word in OVERHEATED_WORDS:
        if find_word(word, prompt):
            out.append(("WARN", "overheated", f'"{word}" can cause glowing eyes; describe what the body does'))

    if "【" in prompt or re.search(r"\b(?:reads?|text|caption|title)\s*:\s*[\"“]", prompt, re.I):
        out.append(("WARN", "generated-text", "asks for readable text; generated text misspells, add it in the edit"))

    if re.search(r"<[^<>\n]*\s[^<>\n]*\s[^<>\n]*\s[^<>\n]*>", prompt):
        out.append(("WARN", "angle-brackets", "angle brackets label a named subject; write sound as plain sentences"))

    # Count the shot itself, not the fixed audio policy and look bible lines.
    # The upper limit is a guess between two of our clips: about 200 words
    # rendered cleanly, about 430 dropped and invented content (findings F11).
    shot_lines = [line for line in prompt.splitlines() if not re.match(FIXED_LINES, line.strip(), re.I)]
    words = len(" ".join(shot_lines).split())
    if words < 60:
        out.append(("WARN", "thin", f"{words} words of shot; it needs its three details, camera, light and sound"))
    elif words > 300:
        out.append(("WARN", "overloaded", f"{words} words of shot; too much for five seconds gets dropped or invented"))

    return out


# Kept under its old name for callers of version 1.
check = check_clip


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def check_scene(text: str, look: str | None = None, references: int | None = None) -> list[tuple[str, str, str]]:
    """Return (level, code, message) for every problem found in one scene prompt file."""
    out: list[tuple[str, str, str]] = []
    add = lambda level, code, message: out.append((level, code, message))  # noqa: E731
    body = scenefile.split(text)[1]
    lower = body.lower()
    found = scenefile.blocks(text)
    names = [b.name for b in found]

    # ---- the blocks and their order ----
    if "STYLE" in names:
        add("ERROR", "style-block", 'rename STYLE to LOOK and paste the film\'s look block, unchanged')
    timed = [b for b in found if b.timed]
    shape = []
    for name in names:
        label = "SEGMENTS" if name.startswith("SEGMENT") or name == "THE TAKE" else name
        if not shape or shape[-1] != label:
            shape.append(label)
    for name in scenefile.ORDER:
        if name not in shape and name not in scenefile.OPTIONAL:
            add("ERROR", "missing-block", f"no {'SEGMENT 1 or THE TAKE' if name == 'SEGMENTS' else name} block")
    wanted = [n for n in scenefile.ORDER if n in shape]
    if [n for n in shape if n in scenefile.ORDER] != wanted:
        add("ERROR", "block-order", "blocks must come in this order: " + ", ".join(scenefile.ORDER).replace("SEGMENTS", "SEGMENT 1..n or THE TAKE"))
    for name in set(names):
        if names.count(name) > 1:
            add("ERROR", "repeated-block", f"{name} appears {names.count(name)} times")

    # ---- the timeline ----
    if timed:
        if any(b.start is None for b in timed):
            add("ERROR", "timeline", 'every SEGMENT heading needs its seconds, e.g. "SEGMENT 2 · HARD CUT 3.6–7.0 s · ..."')
        else:
            joined = all(timed[i].end == timed[i + 1].start for i in range(len(timed) - 1))
            if timed[0].start != 0 or not joined:
                add("ERROR", "timeline", "segments must run from 0.0 to the end with no gap or overlap")
            total = timed[-1].end
            if total != int(total) or not MIN_SECONDS <= total <= MAX_SECONDS:
                add("ERROR", "duration", f"the scene ends at {total:g} s; a scene is a whole number of seconds from {MIN_SECONDS} to {MAX_SECONDS}")
            numbers = [int(b.name.split()[1]) for b in timed if b.name.startswith("SEGMENT")]
            if numbers and numbers != list(range(1, len(numbers) + 1)):
                add("ERROR", "timeline", "segments must be numbered 1, 2, 3 in order")
            for b in timed:
                if b.end - b.start < SHORT_SEGMENT:
                    add("WARN", "short-segment", f"{b.name} is {b.end - b.start:g} s; a shot under {SHORT_SEGMENT:g} s comes out garbled or dropped (F1). Trim in the edit instead")
                for start, end, _ in scenefile.ranges(b.text):
                    if start < b.start - 0.001 or end > b.end + 0.001 or end <= start:
                        add("WARN", "beat-range", f"{b.name} runs {b.start:g}–{b.end:g} s but describes {start:g}–{end:g}")

    # ---- references ----
    declared, used = scenefile.references(text)
    for number in used:
        if number not in declared:
            add("ERROR", "reference-undeclared", f"@Image{number} is used but not declared on its own line under ACTIVE REFERENCES")
    if declared and declared != list(range(1, len(declared) + 1)):
        add("ERROR", "reference-order", "references must be declared as @Image1, @Image2, ... in order")
    if len(declared) > MAX_REFERENCES:
        add("ERROR", "too-many-references", f"{len(declared)} references; the route sends at most {MAX_REFERENCES}")
    if references is not None and len(declared) != references:
        add("ERROR", "reference-count", f"the scene is sent with {references} reference image(s) but declares {len(declared)}")
    for number, line in scenefile.reference_lines(text).items():
        if not re.search(r"\bignore\b|does not control|do not use", line, re.I):
            add("WARN", "reference-scope", f"@Image{number} says what to take but not what to ignore or what it does not control")
    if re.search(r"@\s*video\s*\d", body, re.I):
        add("ERROR", "reference-kind", "only reference images can be sent; remove video and audio references")
    audio = re.findall(r'@\s*audio\s*\d\w*', body, re.I)
    if any(not re.fullmatch(r'@Audio[1-3]', tag) for tag in audio):
        add('ERROR', 'audio-tag', 'Use only @Audio1, @Audio2 or @Audio3. Say whose voice each is.')
    elif audio and set(audio) != {f'@Audio{n}' for n in range(1, len(set(audio))+1)}:
        add('ERROR', 'audio-order', 'Number voices from @Audio1 without gaps. Say whose voice each is.')

    # ---- speech: only dialogue goes in quotes (F16) ----
    lines = scenefile.dialogue_lines(text)
    spoken = set(lines)
    for b in found:
        if b.name == "DIALOGUE":
            continue
        for quote in scenefile.quoted(b.text):
            if quote not in spoken:
                add("ERROR", "quoted-fragment", f'"{quote}" in {b.name} is in quotes but is not a whole line of DIALOGUE; quoted words get spoken aloud. Describe it without quotes')
    action = "\n".join(b.text for b in timed)
    for line in lines:
        count = scenefile.quoted(action).count(line)
        if count == 0:
            add("ERROR", "dialogue-not-placed", f'the line "{line}" is in DIALOGUE but no segment says when it is spoken')
        elif count > 1:
            add("WARN", "dialogue-twice", f'the line "{line}" is written {count} times in the segments; it may be spoken {count} times')
    for b in timed:
        for line in lines:
            at = b.text.find(line) if line in scenefile.quoted(b.text) else -1
            if at == -1:
                continue
            before = [r for r in scenefile.ranges(b.text) if r[2] < at]
            if before:
                start, end, _ = before[-1]
                words = scenefile.spoken_words(line)
                if end > start and words / (end - start) > FAST_LINE:
                    add("WARN", "fast-line", f'"{line}" is {words} spoken words in {end - start:g} s; over {FAST_LINE:g} words a second the speech spills into the next action')
    if lines and "mouth stays closed until" not in lower and "mouth closed until" not in lower:
        add("WARN", "mouth-closed", 'say that the speaker\'s "mouth stays closed until the first word"; speech starts later than written (F18)')

    # ---- words ----
    for word in PLACEHOLDER_WORDS:
        if find_word(word, body):
            add("ERROR", "placeholder-word", f'"{word}" decides nothing; write the detail it stands for')
    for match in sorted({m.group(0).lower() for m in re.finditer(STALL, action, re.I)}):
        add("WARN", "stall-word", f'"{match}" asks for nothing to happen and renders as a still frame; write the action that fills the time')
    for word in OVERHEATED_WORDS:
        if find_word(word, body):
            add("WARN", "overheated", f'"{word}" can cause glowing eyes; describe what the body does')
    if re.search(r"\[\s*claim\b", lower):
        add("ERROR", "open-claim", "an unresolved [CLAIM — to supply] is inside the prompt")
    if scenefile.SLOT.search(body):
        add("ERROR", "unfilled-slot", "the body still has a <slot> from the template (or a name in angle brackets); write the text")
    if look is not None and scenefile.SLOT.search(look):
        add("ERROR", "look-unfilled", "the film's look file still has an unfilled <slot>")
    if HIDDEN.search(body):
        add("ERROR", "hidden-characters", "the body has control or invisible characters; it could not be shown exactly as it is sent")
    if re.search(PRECEDES, lower):
        add("WARN", "precedes-clip", "describes what comes before the scene; that gets rendered (F5)")
    if re.search(r"\bslow[- ]motion\b", lower) and not re.search(r"\bno slow[- ]motion\b", lower):
        add("WARN", "slow-motion", "asks for slow motion; scenes play at real time")

    # ---- light ----
    lighting = next((b for b in found if b.name == "LIGHTING"), None)
    if lighting is not None:
        if not re.search(LIGHT_SIDE, lighting.text, re.I):
            add("WARN", "light-no-side", "LIGHTING does not say which side the light comes from")
        if not re.search(r"\bstops?\b", lighting.text, re.I):
            add("WARN", "light-no-ratio", "LIGHTING does not say how much darker the shadow side and the background are, in stops")
    for match in re.finditer(UNSEEN_SOURCE, body, re.I):
        add("WARN", "unseen-source", f'"{_squash(match.group(0))[:90]}": a light source that is named gets drawn, even when it is said to be unseen (F17). Describe what the light does instead')

    # ---- look ----
    look_block = next((b for b in found if b.name == "LOOK"), None)
    if look_block is not None:
        if look is not None and _squash(look_block.text) != _squash(look):
            add("ERROR", "look-mismatch", "the LOOK block is not the film's look file, word for word")
        if "no slow motion" not in look_block.text.lower():
            add("WARN", "no-realtime", 'the LOOK block should say "Real-time motion, no slow motion"')

    # ---- habits that keep a take usable ----
    if not re.search(r"into the lens|at the lens|never into it", lower):
        add("WARN", "no-lens-rule", 'say that nobody looks into the lens')
    if re.search(r"\b(?:screen|monitor|laptop|phone)\b", lower) and not re.search(SCREEN_RULE, lower):
        add("WARN", "screen-rule", "a screen is in the scene; say where it is and that its face is never visible. Generated screens show garbled text (F2)")
    if "no subtitles" not in lower:
        add("WARN", "no-subtitle-ban", 'end POSITIVE CONSTRAINTS with "No subtitles, no on-screen text."; every word is added in the edit')

    size = len(body.encode("utf-8"))
    if size > MAX_BYTES:
        add("ERROR", "prompt-too-long", f"the body is {size:,} bytes; the route accepts {MAX_BYTES:,}")
    elif size > LONGEST_SENT:
        add("WARN", "long-prompt", f"the body is {size:,} bytes; the longest that has run is about {LONGEST_SENT:,}")

    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*")
    parser.add_argument("--look", help="the film's look file; a scene's LOOK block must match it")
    parser.add_argument("--references", type=int, help="how many reference images the scene is sent with")
    args = parser.parse_args(argv)
    if not args.files:
        print(__doc__)
        return 2
    look = None
    if args.look:
        with open(args.look, encoding="utf-8-sig") as handle:
            look = handle.read()
    failed = False
    for path in args.files:
        if path == "-":
            # Read as UTF-8 whatever the console's code page is: the headings use "·" and "–".
            text = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace")
        else:
            with open(path, encoding="utf-8-sig") as handle:
                text = handle.read()
        if scenefile.is_scene(text):
            reports = [(f"{path} scene", check_scene(text, look, args.references))]
        else:
            prompts = split_prompts(text)
            reports = [(f"{path} prompt {n}/{len(prompts)}", check_clip(p)) for n, p in enumerate(prompts, 1)]
        for label, problems in reports:
            if not problems:
                print(f"{label}: ok")
            for level, code, message in problems:
                failed = failed or level == "ERROR"
                print(f"{label}: {level} {code}: {message}")
    return 1 if failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
