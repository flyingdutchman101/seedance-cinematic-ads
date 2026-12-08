"""The gates of a film made with the seedance-cinematic-ads skill.

    python film.py init DIR --code CODE --title "TITLE"   Create a film folder from the templates
    python film.py status FILM.json [--scene ID] [--require GATE]
    python film.py approve FILM.json GATE --by "who, when, their words"
    python film.py pad SHEET.png OUT.png [--ratio 2.4]    Pad a character sheet for Seedance
    python film.py board OUT.jpg IMAGE IMAGE [...]        Put images side by side for a review

A film is described by one manifest, film.json. The gates, in order: brief
(the keeper choice, what is advertised and what may be claimed), creative (the idea, the scenes,
the people, the script and the lighting decision), casting, sheets, plates,
prompts. `status` checks every gate that a machine can check (files exist,
sizes, the prompt rules, the same look in every scene, the approved script and
cut plan in every prompt, the identifying details) and shows which approvals
are recorded. A gate passes only when its checks pass AND its
approval is recorded AND the files it covers have not changed since.
`--require GATE` exits 1 unless that gate and every gate before it pass;
scene_job.py uses it, so no scene can be quoted or sent early.

`approve` records what the user said, with a fingerprint of the gate's files.
It is not the approval: ask the user first, and write their words, not yours.

What no script here can check is said in the output: whether a face matches,
whether the light is right, whether a line was spoken. Those are review steps.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import voice_reference  # noqa: E402
import lint_prompt  # noqa: E402
import scenefile  # noqa: E402

GATES = ["brief", "creative", "casting", "sheets", "plates", "prompts"]
MAX_WORDS_PER_SECOND = 4.5  # more speech than this cannot fit a scene; the same figure as the linter's fast-line warning
MAX_SHEET_RATIO = 2.5       # Seedance refuses wider reference images (finding F15)
# The lighting styles of references/lighting-styles.md.
STYLES = ["window-side", "overcast", "low-sun", "lamps-in-frame", "screen", "backlit-window", "two-colour"]
TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates")
IDENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
SLOT = scenefile.SLOT       # text still in angle brackets is a template slot nobody filled
REVIEW_ANSWERS = 10         # the Answer lines review_clip.py writes; a review with fewer was cut down


def words_of(value) -> str:
    """A manifest value as text: stripped when it is a string, empty for anything else."""
    return value.strip() if isinstance(value, str) else ""


def objects(data, key: str) -> list[dict]:
    """The objects under a manifest key; an empty list when the key holds anything but a list."""
    value = data.get(key) if isinstance(data, dict) else None
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def strings(value) -> list[str]:
    """A manifest value as a list of strings; anything else in it, or instead of it, is left out."""
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def refs_of(scene: dict) -> list[str]:
    """The references of a scene, or an empty list when the manifest holds something else there."""
    value = scene.get("references")
    return [ref for ref in value if isinstance(ref, str)] if isinstance(value, list) else []


class Film:
    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        self.root = os.path.dirname(self.path)
        with open(self.path, encoding="utf-8-sig") as handle:
            self.data = json.load(handle)
        if not isinstance(self.data, dict):
            self.data = {}          # every gate then reports what is missing

    def file(self, relative) -> str | None:
        """The full path of a file named in the manifest, or None when it is not a path inside the film folder."""
        if not isinstance(relative, str) or not relative.strip() or os.path.isabs(relative):
            return None
        full = os.path.normpath(os.path.join(self.root, relative))
        try:
            inside = os.path.commonpath([self.root, full]) == self.root
        except ValueError:
            inside = False
        return full if inside else None

    def exists(self, relative) -> bool:
        full = self.file(relative)
        return bool(full) and os.path.isfile(full)

    def _find(self, key: str, ident: str) -> dict | None:
        return next((c for c in objects(self.data, key) if c.get("id") == ident), None)

    def character(self, ident: str) -> dict | None:
        return self._find("characters", ident)

    def location(self, ident: str) -> dict | None:
        return self._find("locations", ident)

    def scene(self, ident: str) -> dict | None:
        return self._find("scenes", ident)

    def _approval(self, gate: str):
        approvals = self.data.get("approvals")
        return approvals.get(gate) if isinstance(approvals, dict) else None

    def approval(self, gate: str) -> str:
        """Who approved the gate, in their words. Only an approval recorded by `film.py approve` counts:
        it carries a fingerprint of what was approved. Words typed into the manifest by hand do not."""
        value = self._approval(gate)
        if isinstance(value, dict) and isinstance(value.get("files"), str) and value["files"]:
            return words_of(value.get("by"))
        return ""

    def approved_files(self, gate: str) -> str | None:
        """The fingerprint of what the gate covered at the time of approval."""
        value = self._approval(gate)
        return value.get("files") if isinstance(value, dict) and isinstance(value.get("files"), str) else None

    def typed_by_hand(self, gate: str) -> bool:
        """Something is written under the gate's approval, but not by `film.py approve`."""
        return bool(self._approval(gate)) and not self.approval(gate)

    def look_file(self, scene: dict) -> str | None:
        return self.file(scene.get("look") or self.data.get("look"))

    def blocking_file(self, name):
        path = self.file(name)
        if (path and ':' not in name and path.lower().endswith('.png') and os.path.isfile(path)
                and os.path.normcase(os.path.realpath(path)) == os.path.normcase(path)
                and os.path.getsize(path) <= 20_000_000):
            with open(path,'rb') as f:
                if f.read(8) == b'\x89PNG\r\n\x1a\n': return path
        return None

    def reference_files(self, scene: dict) -> list[tuple[str, str | None]]:
        """(label, file) for each reference of a scene, in the order they are sent."""
        out = []
        for ref in refs_of(scene):
            kind, _, ident = ref.partition(":")
            if kind == "character":
                found = self.character(ident)
                out.append((ref, self.file(found.get("sheet_padded")) if found else None))
            elif kind == "location":
                found = self.location(ident)
                out.append((ref, self.file(found.get("plate")) if found else None))
            elif kind == 'blocking':
                out.append((ref,self.blocking_file(ident)))
            else:
                out.append((ref, None))
        return out

    def takes(self, scene_id: str) -> list[tuple[int, str]]:
        if not isinstance(scene_id, str) or not IDENT.match(scene_id):
            return []
        folder = os.path.join(self.root, "runs", scene_id)
        if not os.path.isdir(folder):
            return []
        found = []
        for name in os.listdir(folder):
            if name.startswith("take") and name[4:].isdigit():
                found.append((int(name[4:]), os.path.join(folder, name)))
        return sorted(found)


def image_size(path: str) -> tuple[int, int] | None:
    """(width, height) of an image, read with ffprobe; None when it cannot be read."""
    try:
        done = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=60)
        width, height = done.stdout.strip().split(",")[:2]
        return int(width), int(height)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def review_state(folder: str) -> str:
    """Whether the take's review.md has all its Answer lines and its Verdict line filled in."""
    path = os.path.join(folder, "review.md")
    if not os.path.isfile(path):
        return "NOT REVIEWED (run review_clip.py with --out set to the take folder)"
    with open(path, encoding="utf-8-sig") as handle:
        lines = [line.strip() for line in handle.read().split("\n")]
    answers = [line for line in lines if line.startswith("Answer:")]
    verdicts = [line for line in lines if line.startswith("Verdict:")]
    if len(answers) < REVIEW_ANSWERS or len(verdicts) != 1:
        return f"NOT REVIEWED (review.md has {len(answers)} of {REVIEW_ANSWERS} Answer lines and {len(verdicts)} Verdict line(s))"
    blank = sum(1 for line in answers + verdicts if not line.split(":", 1)[1].strip())
    if blank:
        return f"REVIEW OPEN ({blank} of {len(answers) + len(verdicts)} lines blank)"
    return "reviewed: " + verdicts[0].split(":", 1)[1].strip()[:80]


def take_state(folder: str) -> str:
    has = {name: os.path.isfile(os.path.join(folder, name)) for name in ("quote.json", "approval.json", "submit_started.json", "job.json", "status.json")}
    if has["status.json"]:
        try:
            with open(os.path.join(folder, "status.json"), encoding="utf-8") as handle:
                status = json.load(handle)
        except (OSError, ValueError):
            return "status file unreadable"
        if status.get("status") != "completed":
            return f"{status.get('status', 'finished')}: nothing to review"
        return f"completed{', clip saved' if status.get('clip') else ''}, {review_state(folder)}"
    if has["job.json"]:
        return "sent, not collected"
    if has["submit_started.json"]:
        if os.path.isfile(os.path.join(folder, "outcome.txt")):
            return "outcome was unknown; the user checked (outcome.txt)"
        return "OUTCOME UNKNOWN: a send was started and never confirmed. Do not send again; check the Krea history"
    if has["approval.json"]:
        return "approved, not sent"
    if has["quote.json"]:
        return "quoted, waiting for the user's approval"
    return "empty"


def problems(film: Film, scene_id: str | None = None) -> dict[str, list[str]]:
    """What stops each gate from passing, from the files alone. An empty list is a pass."""
    data = film.data
    out: dict[str, list[str]] = {gate: [] for gate in GATES}
    listed = lambda key: objects(data, key)  # noqa: E731
    scenes = listed("scenes")
    if scene_id is not None:
        scenes = [s for s in scenes if s.get("id") == scene_id]
        if not scenes:
            out["prompts"].append(f"no scene with the id {scene_id!r} in the manifest")
    used = {ref for s in scenes for ref in refs_of(s)}
    characters = [c for c in listed("characters") if scene_id is None or f"character:{c.get('id')}" in used]
    locations = [c for c in listed("locations") if scene_id is None or f"location:{c.get('id')}" in used]

    # ---- brief ----
    if not film.exists(data.get("brief")):
        out["brief"].append("the brief file is missing (it must be a path inside the film folder)")
    for key in ("title", "code"):
        if not str(data.get(key, "")).strip():
            out["brief"].append(f'the manifest has no "{key}"')
    if str(data.get("code", "")).strip() and not IDENT.match(str(data.get("code"))):
        out["brief"].append('the "code" may hold only letters, digits, "_" and "-"')
    keeper = data.get("keeper")
    if not isinstance(keeper, dict):
        out["brief"].append("Ask the user how to render keepers and record the choice in keeper.")
    else:
        mode = keeper.get("mode")
        if mode not in ("finish-draft", "new-take"):
            out["brief"].append("Set keeper.mode to finish-draft or new-take.")
        else:
            sizes = ("1080p", "4k") if mode == "finish-draft" else ("480p", "720p", "1080p")
            if keeper.get("resolution") not in sizes:
                out["brief"].append(f"For {mode}, set keeper.resolution to one of {', '.join(sizes)}.")
        asked = words_of(keeper.get("asked"))
        if len(asked) < 10 or len(asked.split()) < 4:
            out["brief"].append("In keeper.asked record who answered, when, and their words.")

    # ---- creative: the idea, the scenes, the people, the script and the lighting decision ----
    # The creative gate covers the whole film: a scene filter does not narrow it.
    creative = film.file(data.get("creative"))
    if not creative or not os.path.isfile(creative):
        out["creative"].append("the creative file is missing")
    else:
        with open(creative, encoding="utf-8-sig") as handle:
            if SLOT.search(handle.read()):
                out["creative"].append("the creative file still has an unfilled <slot>")
    for key, least in (("idea", 20), ("style", 10), ("style_reason", 20)):
        if len(words_of(data.get(key))) < least:
            out["creative"].append(f'the manifest has no "{key}"')
    for c in listed("characters"):
        who = c.get("id", "?")
        if not words_of(c.get("name")):
            out["creative"].append(f'{who}: the character has no "name"')
        if not words_of(c.get("role")):
            out["creative"].append(f'{who}: the character has no "role"')
    for loc in listed("locations"):
        where = loc.get("id", "?")
        if 'plate_style' in loc:
            style = loc['plate_style']
            strength = style.get('strength') if isinstance(style, dict) else None
            if (not isinstance(style, dict) or set(style) != {'image', 'strength'} or
                    not film.exists(style.get('image')) or type(strength) not in (int, float) or
                    not 0.3 <= strength <= 1 or round(strength, 2) != strength):
                out['creative'].append(f'{where}: omit plate_style or give an image in the film folder and a strength from 0.3 to 1.0 (two decimals at most).')
        if len(words_of(loc.get("description"))) < 10:
            out["creative"].append(f'{where}: the location has no "description"')
        if loc.get("light") not in STYLES:
            out["creative"].append(f"{where}: name the lighting style of this location in \"light\": one of {', '.join(STYLES)}")
    for key in ("characters", "locations", "scenes"):
        ids = [item.get("id") for item in listed(key)]
        if any(not isinstance(i, str) or not IDENT.match(i) for i in ids):
            out["creative"].append(f'{key}: every entry needs an "id" of letters, digits, "_" and "-"')
        elif len(set(ids)) != len(ids):
            out["creative"].append(f"{key}: an id is used twice")
    for s in listed("scenes"):
        sid = s.get("id", "?")
        seconds = s.get("seconds")
        whole = type(seconds) is int and 4 <= seconds <= 30
        if not whole:
            out["creative"].append(f'{sid}: "seconds" must be a whole number from 4 to 30')
        if len(words_of(s.get("beat"))) < 10:
            out["creative"].append(f'{sid}: the scene has no "beat" (what happens and what changes)')
        cuts = s.get("cuts")
        if not isinstance(cuts, list) or not all(type(c) in (int, float) for c in cuts):
            out["creative"].append(f'{sid}: "cuts" must be a list of the planned cut times in seconds; an empty list for one continuous take')
        elif whole and (cuts != sorted(set(cuts)) or any(not 0 < c < seconds for c in cuts)):
            out["creative"].append(f"{sid}: the planned cut times must rise and lie inside the scene's {seconds} s")
        lines = s.get("lines")
        if not isinstance(lines, list) or not all(isinstance(item, dict) and words_of(item.get("speaker")) and words_of(item.get("text")) for item in lines):
            out["creative"].append(f'{sid}: "lines" must be a list of {{"speaker", "text"}}; an empty list for a scene without speech')
        else:
            words = sum(scenefile.spoken_words(item["text"]) for item in lines)
            if whole and words / seconds > MAX_WORDS_PER_SECOND:
                out["creative"].append(f"{sid}: {words} spoken words do not fit {seconds} s")
            for item in lines:
                if re.search(r"\[\s*claim\b", item["text"], re.I):
                    out["creative"].append(f"{sid}: a line of the script still holds an unresolved [CLAIM ...]")
                if re.search(r'["“”„«»‘’{}]', item["text"]) or re.search(r"(?<!\w)'[^'\n]+'(?!\w)", item["text"]):
                    out["creative"].append(f"{sid}: a line of the script holds a quote mark or a brace; write it without")
        if not isinstance(s.get("references"), list) or not all(isinstance(ref, str) for ref in s["references"]):
            out["creative"].append(f'{sid}: "references" must be a list such as ["character:<id>", "location:<id>"]')
        for ref in refs_of(s):
            kind, _, ident = ref.partition(":")
            if kind == 'blocking':
                path = film.blocking_file(ident)
                if not path or not os.path.isfile(path) or not image_size(path):
                    out['plates'].append(f'{sid}: {ident!r} is not a usable blocking reference. Choose a readable .png (PNG bytes, at most 20 MB) at a film-relative path, without symlinks, junctions or a drive prefix.')
                continue
            if (film.character(ident) if kind == "character" else film.location(ident) if kind == "location" else None) is None:
                out["creative"].append(f"{sid}: the reference {ref!r} is not in the manifest")

    # ---- casting ----
    if not listed("characters"):
        out["casting"].append("the manifest lists no characters")
    for c in characters:
        who = c.get("id", "?")
        if not IDENT.match(str(who)):
            out["casting"].append(f'{who}: an id may hold only letters, digits, "_" and "-"')
        photos = {film.file(p) for p in strings(c.get("photos")) if film.exists(p)}
        if len(photos) < 2:
            out["casting"].append(f"{who}: needs at least two different real photos of one person on disk; found {len(photos)}")
        if len(str(c.get("rights", "")).strip()) < 10:
            out["casting"].append(f"{who}: no rights note for the photos")
        if not film.exists(c.get("bible")):
            out["casting"].append(f"{who}: the character bible file is missing")
        details = [d for d in strings(c.get("identifying_details")) if d.strip()]
        if len(details) != 2:
            out["casting"].append(f"{who}: name exactly two identifying details; found {len(details)}")

    # ---- sheets ----
    for c in characters:
        who = c.get("id", "?")
        if 'voice' in c:
            try:
                voice_reference.inspect_voice(film, c)
            except (ValueError, OSError) as error:
                out['sheets'].append(f'{who}: {error}')
        if not film.exists(c.get("sheet")):
            out["sheets"].append(f"{who}: the character sheet is missing")
        padded = film.file(c.get("sheet_padded"))
        if not padded or not os.path.isfile(padded):
            out["sheets"].append(f"{who}: the padded sheet for Seedance is missing (film.py pad)")
        else:
            size = image_size(padded)
            if size is None:
                out["sheets"].append(f"{who}: the padded sheet could not be read")
            elif size[0] / size[1] > MAX_SHEET_RATIO:
                out["sheets"].append(f"{who}: the padded sheet is {size[0]}x{size[1]}, wider than {MAX_SHEET_RATIO}:1")

    # ---- plates ----
    if not listed("locations") and len(str(data.get("no_plates_reason", "")).strip()) < 10:
        out["plates"].append('the manifest lists no locations; add them, or say in "no_plates_reason" why this film is made without plates')
    for loc in locations:
        where = loc.get("id", "?")
        if not IDENT.match(str(where)):
            out["plates"].append(f'{where}: an id may hold only letters, digits, "_" and "-"')
        plate = film.file(loc.get("plate"))
        if not plate or not os.path.isfile(plate):
            out["plates"].append(f"{where}: the location plate is missing")
        else:
            size = image_size(plate)
            if size is None:
                out["plates"].append(f"{where}: the plate could not be read")
            elif abs(size[0] / size[1] - 16 / 9) > 0.03:
                out["plates"].append(f"{where}: the plate is {size[0]}x{size[1]}, not 16:9")
        if loc.get("light") in STYLES and loc.get("plate_matches_light") is not True and len(str(loc.get("light_exception", "")).strip()) < 10:
            out["plates"].append(
                f"{where}: the plate is not lit the way the scene will be ({loc.get('light')}). The model follows one and loses the other (F20). "
                "Relight the plate and set plate_matches_light to true, or record a light_exception with the user's reason")

    # ---- prompts ----
    if not listed("scenes"):
        out["prompts"].append("the manifest lists no scenes")
    for s in scenes:
        sid = s.get("id", "?")
        if not IDENT.match(str(sid)):
            out["prompts"].append(f'{sid}: an id may hold only letters, digits, "_" and "-"')
            continue
        look_path = film.look_file(s)
        look = None
        if not look_path or not os.path.isfile(look_path):
            out["prompts"].append(f"{sid}: the look file is missing")
        else:
            with open(look_path, encoding="utf-8-sig") as handle:
                look = handle.read()
            if SLOT.search(look):
                out["prompts"].append(f"{sid}: the look file still has an unfilled <slot>")
        prompt_path = film.file(s.get("prompt"))
        if not prompt_path or not os.path.isfile(prompt_path):
            out["prompts"].append(f"{sid}: the prompt file is missing")
            continue
        with open(prompt_path, encoding="utf-8-sig") as handle:
            text = handle.read()
        if not scenefile.is_scene(text):
            out["prompts"].append(f'{sid}: the prompt has no "SCENE CONTEXT" line; it is not a scene prompt')
            continue
        refs = refs_of(s)
        if not refs:
            out["prompts"].append(f"{sid}: the scene lists no references")
        for level, code, message in lint_prompt.check_scene(text, look, len(refs)):
            if level == "ERROR":
                out["prompts"].append(f"{sid}: {code}: {message}")
        length = scenefile.duration(text)
        if length is not None and length != s.get("seconds"):
            out["prompts"].append(f"{sid}: the prompt runs {length:g} s and the manifest says {s.get('seconds')} s")
        # The script and the cut plan approved at the creative gate are what the prompt must hold.
        approved = None
        if isinstance(s.get("lines"), list):
            approved = [(scenefile.speaker_name(words_of(item.get("speaker"))), words_of(item.get("text"))) for item in s["lines"] if isinstance(item, dict)]
        if approved is None or scenefile.dialogue_script(text) != approved:
            out["prompts"].append(f"{sid}: the DIALOGUE block does not hold the approved script, speaker by speaker and line for line; "
                                  f"approved: {[f'{who}: {line}' for who, line in approved or []]}")
        planned = None
        if isinstance(s.get("cuts"), list) and all(type(c) in (int, float) for c in s["cuts"]):
            planned = [float(c) for c in s["cuts"]]
        if planned is None or planned != scenefile.cut_times(text):
            out["prompts"].append(f"{sid}: the prompt cuts at {scenefile.cut_times(text)} and the approved cut plan is {s.get('cuts')}")
        # Reference N is sent as @ImageN, so line N under ACTIVE REFERENCES has to describe that same thing.
        lines = scenefile.reference_lines(text)
        for number, ref in enumerate(refs, 1):
            kind, _, ident = ref.partition(":")
            found = film.character(ident) if kind == "character" else film.location(ident) if kind == "location" else None
            line = lines.get(number, "")
            if kind == 'blocking':
                if 'blocking reference' not in line.casefold():
                    out['prompts'].append(f'{sid}: identify @Image{number} as a blocking reference')
            elif found is None:
                out["prompts"].append(f"{sid}: the reference {ref!r} is not in the manifest")
            elif kind == "character":
                for detail in strings(found.get("identifying_details")):
                    if str(detail).strip() and str(detail) not in line:
                        out["prompts"].append(f'{sid}: the identifying detail "{detail}" of {ident} is not in the @Image{number} line word for word')
            elif "location reference" not in line.lower():
                out["prompts"].append(f'{sid}: @Image{number} is sent as the plate of {ident}, but its line does not say "location reference"')
    return out


def creative_fields(film: Film) -> dict:
    """What the creative approval covers besides its file: the decisions written in the manifest."""
    data = film.data
    pick = lambda key, keys: [{k: c.get(k) for k in keys} for c in objects(data, key)]  # noqa: E731
    return {"idea": data.get("idea"), "style": data.get("style"), "style_reason": data.get("style_reason"),
            "characters": pick("characters", ("id", "name", "role")),
            "locations": pick("locations", ("id", "description", "light")),
            "scenes": pick("scenes", ("id", "seconds", "beat", "lines", "cuts", "references"))}


def gate_covers(film: Film, gate: str) -> tuple[dict, list[str]]:
    """What an approval of the gate covers: the manifest fields the gate decides on, and the files.
    The fields say which file belongs to which person, place or scene, so giving one person another's
    sheet is a change even though no file changed."""
    data = film.data
    pick = lambda key, keys: [{k: c.get(k) for k in keys} for c in objects(data, key)]  # noqa: E731
    chars, fields, files = objects(data, "characters"), {}, []
    if gate == "brief":
        fields, files = {"keeper": data.get("keeper"), "title": data.get("title"), "code": data.get("code"), "brief": data.get("brief")}, [data.get("brief")]
    elif gate == "creative":
        fields, files = creative_fields(film), [data.get("creative")]
        # Do not add a null field to older films: their approval still covers the same data.
        for entry, loc in zip(fields['locations'], objects(data, 'locations')):
            if 'plate_style' in loc:
                entry['plate_style'] = loc['plate_style']
                if isinstance(loc['plate_style'], dict):
                    files.append(loc['plate_style'].get('image'))
    elif gate == "casting":
        fields = {"characters": pick("characters", ("id", "photos", "rights", "bible", "identifying_details"))}
        files = [p for c in chars for p in [*strings(c.get("photos")), c.get("bible")]]
    elif gate == "sheets":
        fields = {"characters": pick("characters", ("id", "sheet", "sheet_padded"))}
        files = [p for c in chars for p in (c.get("sheet"), c.get("sheet_padded"))]
        for entry, char in zip(fields['characters'], chars):
            if 'voice' in char:
                entry['voice'] = char['voice']
                if isinstance(char['voice'], dict):
                    name = char['voice'].get('audio')
                    try:
                        voice_reference.contained(film, name)
                    except (OSError, ValueError):
                        continue
                    files.append(name)
    elif gate == "plates":
        fields = {"locations": pick("locations", ("id", "plate", "light", "plate_matches_light", "light_exception")), "no_plates_reason": data.get("no_plates_reason")}
        files = [loc.get("plate") for loc in objects(data, "locations")]
        for scene in objects(data,'scenes'):
            for ref in refs_of(scene):
                kind, _, name = ref.partition(':')
                if kind == 'blocking':
                    fields.setdefault('blocking',[]).append([scene.get('id'),name])
                    if film.blocking_file(name): files.append(name)
    elif gate == "prompts":
        fields = {"look": data.get("look"), "scenes": pick("scenes", ("id", "prompt", "look", "references"))}
        files = [data.get("look")] + [p for s in objects(data, "scenes") for p in (s.get("prompt"), s.get("look"))]
    return fields, sorted({full for full in (film.file(n) for n in files) if full and os.path.isfile(full)})


def files_fingerprint(film: Film, gate: str) -> str:
    """One hash over everything `gate_covers` returns. Each part is written with its length, so two
    different sets of parts cannot run together into the same bytes."""
    fields, files = gate_covers(film, gate)
    digest = hashlib.sha256()

    def part(raw: bytes) -> None:
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)

    part(json.dumps(fields, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8"))
    for path in files:
        part(os.path.relpath(path, film.root).replace("\\", "/").encode("utf-8"))
        with open(path, "rb") as handle:
            part(hashlib.sha256(handle.read()).digest())
    return digest.hexdigest()


def gate_report(film: Film, scene_id: str | None = None) -> list[tuple[str, bool, list[str], str]]:
    """(gate, passed, problems, approval) in order."""
    found = problems(film, scene_id)
    out = []
    for gate in GATES:
        recorded = film.approved_files(gate)
        if film.approval(gate) and recorded is not None and recorded != files_fingerprint(film, gate):
            found[gate].append("a file changed after the approval was recorded; show the change to the user and ask again")
            fields, _ = gate_covers(film, gate)
            covered = film._approval(gate).get('fields')
            # Of records predating field lists, the known scope change is the brief's keeper.
            missing = (fields.keys() - set(strings(covered)) if isinstance(covered, list)
                       else {'keeper'} if gate == 'brief' else set())
            for field in sorted(missing):
                label = 'how keepers are rendered (keeper)' if field == 'keeper' else field
                found[gate].append(f'the {gate} gate covers {label}; this approval does not say that it did. Ask the user and approve again')
        out.append((gate, not found[gate] and bool(film.approval(gate)), found[gate], film.approval(gate)))
    return out


def first_blocked(film: Film, require: str, scene_id: str | None = None) -> str | None:
    """The first gate up to and including `require` that does not pass, with why; None when all pass."""
    for gate, passed, found, _ in gate_report(film, scene_id):
        if not passed:
            why = "; ".join(found) if found else "its approval is not recorded in the manifest"
            return f"gate '{gate}' is not passed: {why}"
        if gate == require:
            return None
    return f"unknown gate {require!r}"


def lint_warnings(film: Film, scene_id: str | None = None) -> list[str]:
    out = []
    for s in objects(film.data, "scenes"):
        if scene_id is not None and s.get("id") != scene_id:
            continue
        path, look_path = film.file(s.get("prompt")), film.look_file(s)
        if not path or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8-sig") as handle:
            text = handle.read()
        look = None
        if look_path and os.path.isfile(look_path):
            with open(look_path, encoding="utf-8-sig") as handle:
                look = handle.read()
        if scenefile.is_scene(text):
            out += [f"{s.get('id')}: {code}: {message}" for level, code, message in lint_prompt.check_scene(text, look, len(refs_of(s))) if level == "WARN"]
    return out


def cmd_status(args) -> int:
    film = Film(args.manifest)
    print(f"{film.data.get('title', '?')} · {film.data.get('code', '?')} · style: {film.data.get('style', '?')}" + (f" · scene {args.scene}" if args.scene else ""))
    for gate, passed, found, approval in gate_report(film, args.scene):
        state = "PASS" if passed else "BLOCKED" if found else "WAITING FOR APPROVAL"
        print(f"\n[{state}] {gate}" + (f" — approved: {approval}" if approval else ""))
        if film.typed_by_hand(gate):
            print("    - an approval typed into the manifest by hand does not count; record the user's words with `film.py approve`")
        for line in found:
            print(f"    - {line}")
    warnings = lint_warnings(film, args.scene)
    if warnings:
        print("\nPrompt warnings (read each; fix it or know why it stands):")
        for line in warnings:
            print(f"    - {line}")
    print("\nTakes:")
    any_take = False
    for s in objects(film.data, "scenes"):
        if args.scene and s.get("id") != args.scene:
            continue
        for number, folder in film.takes(s.get("id", "")):
            any_take = True
            print(f"    {s.get('id')} take {number}: {take_state(folder)}")
    if not any_take:
        print("    none")
    print("\nNot checked by any script: likeness to the photos, the light in a plate or a clip, acting, artifacts, and what was said. Those are the review steps.")
    if args.require:
        blocked = first_blocked(film, args.require, args.scene)
        if blocked:
            print(f"\nNOT READY: {blocked}")
            return 1
        print(f"\nREADY: every gate up to '{args.require}' passes.")
    return 0


def cmd_approve(args) -> int:
    film = Film(args.manifest)
    if len(args.by.strip()) < 10:
        print("Record who approved, when, and their words.")
        return 1
    found = problems(film)
    passed_before = {gate: passed for gate, passed, _, _ in gate_report(film)}
    for gate in GATES:
        if gate == args.gate:
            break
        if not passed_before[gate]:
            print(f"Not recorded: gate '{gate}' comes first and is not passed.")
            return 1
    if found[args.gate]:
        print(f"Not recorded: gate '{args.gate}' still has problems:")
        for line in found[args.gate]:
            print(f"    - {line}")
        return 1
    if not isinstance(film.data.get("approvals"), dict):
        film.data["approvals"] = {}          # whatever was there held no approval
    film.data["approvals"][args.gate] = {
        "by": args.by.strip(), "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": files_fingerprint(film, args.gate), "fields": sorted(gate_covers(film, args.gate)[0])}
    with open(film.path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(film.data, handle, indent=1, ensure_ascii=False)
    print(f"recorded: gate '{args.gate}' approved by: {args.by.strip()}")
    return 0


def cmd_init(args) -> int:
    target = os.path.abspath(args.dir)
    if not IDENT.match(args.code):
        print('the code may hold only letters, digits, "_" and "-"')
        return 1
    if os.path.exists(os.path.join(target, "film.json")):
        print(f"{target} already has a film.json; nothing changed")
        return 1
    for folder in ("cast", "characters", "sheets", "plates", "prompts", "runs", "clips", "post"):
        os.makedirs(os.path.join(target, folder), exist_ok=True)
    for name in ("film.json", "brief.md", "creative.md", "look.txt", "edit-plan.md"):
        if os.path.exists(os.path.join(target, name)):
            print(f"kept the existing {name}")
            continue
        with open(os.path.join(TEMPLATES, name), encoding="utf-8") as handle:
            text = handle.read().replace("FILM_CODE", args.code).replace("FILM_TITLE", args.title)
        with open(os.path.join(target, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    shutil.copyfile(os.path.join(TEMPLATES, "scene.txt"), os.path.join(target, "prompts", "_scene_template.txt"))
    shutil.copyfile(os.path.join(TEMPLATES, "character.md"), os.path.join(target, "characters", "_character_template.md"))
    print(f"created {target}\nnext: ask the user how to render keepers and at which resolution before writing brief.md; python film.py status {os.path.join(target, 'film.json')}")
    return 0


def cmd_pad(args) -> int:
    if os.path.exists(args.out):
        print(f"{args.out} exists already; not overwritten")
        return 1
    size = image_size(args.source)
    if size is None:
        print("the sheet could not be read (is ffprobe installed?)")
        return 1
    width, height = size
    if width / height <= args.ratio:
        shutil.copyfile(args.source, args.out)
        print(f"{width}x{height} is already {width / height:.2f}:1; copied unchanged")
        return 0
    new_height = int(round(width / args.ratio / 2) * 2)
    pixel = subprocess.run(["ffmpeg", "-v", "error", "-i", args.source, "-frames:v", "1", "-vf", "crop=1:1:4:4,format=rgb24", "-f", "rawvideo", "-"],
                           capture_output=True, timeout=120).stdout[:3]
    colour = "0x" + (pixel.hex() if len(pixel) == 3 else "808080")
    done = subprocess.run(["ffmpeg", "-v", "error", "-n", "-i", args.source, "-vf", f"pad={width}:{new_height}:0:(oh-ih)/2:color={colour}", "-frames:v", "1", "-update", "1", args.out],
                          capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        print(done.stderr.strip()[-400:])
        return 1
    print(f"{width}x{height} padded to {width}x{new_height} ({width / new_height:.2f}:1) with {colour}")
    return 0


def cmd_board(args) -> int:
    inputs, chains = [], []
    for index, image in enumerate(args.images):
        inputs += ["-i", image]
        chains.append(f"[{index}:v]scale=-2:{args.height}[v{index}]")
    graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(len(args.images))) + f"hstack=inputs={len(args.images)}"
    if len(args.images) == 1:
        graph = f"[0:v]scale=-2:{args.height}"
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-frames:v", "1", "-update", "1", "-q:v", "2", args.out],
                          capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        print(done.stderr.strip()[-400:])
        return 1
    print(f"board saved: {args.out}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init"); init.add_argument("dir"); init.add_argument("--code", required=True); init.add_argument("--title", required=True)
    status = sub.add_parser("status"); status.add_argument("manifest"); status.add_argument("--scene"); status.add_argument("--require", choices=GATES)
    approve = sub.add_parser("approve"); approve.add_argument("manifest"); approve.add_argument("gate", choices=GATES); approve.add_argument("--by", required=True)
    pad = sub.add_parser("pad"); pad.add_argument("source"); pad.add_argument("out"); pad.add_argument("--ratio", type=float, default=2.4)
    board = sub.add_parser("board"); board.add_argument("out"); board.add_argument("images", nargs="+"); board.add_argument("--height", type=int, default=720)
    args = parser.parse_args(argv)
    return {"init": cmd_init, "status": cmd_status, "approve": cmd_approve, "pad": cmd_pad, "board": cmd_board}[args.command](args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
