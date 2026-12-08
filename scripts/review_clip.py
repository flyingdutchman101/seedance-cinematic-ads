"""Measure a generated clip and lay out its review.

    python review_clip.py CLIP.mp4 --out FOLDER [--prompt SCENE.txt] [--no-transcript]

Writes into FOLDER:
    sheet.jpg        four frames a second, to read the whole clip at a glance
    last.png         the last frame
    still_N.png      one frame from the middle of each written segment
    measures.json    everything measured
    review.md        the measured facts, the machine's flags, and the checklist
                     that has to be answered by looking and listening

With --prompt, the clip is compared with what the scene asked for: its length
and where its cuts and dialogue were written. Needs ffmpeg and ffprobe.
A local speech model, when available, supplies a transcript for comparison.
It cannot identify speakers or verify the words. The checklist stays open
until someone reviews the picture and sound.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenefile  # noqa: E402

CUT_TOLERANCE = 0.35        # seconds between a written cut and a detected one before it is flagged
FROZEN = 0.15               # mean frame difference under which a second looks like a still frame
LOUD = -28.0                # dB, above which a quarter second counts as a sound event
CELLS = ["top left", "top centre", "top right", "middle left", "centre", "middle right", "bottom left", "bottom centre", "bottom right"]


def clip_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str], binary: bool = False):
    done = subprocess.run(command, capture_output=True, timeout=900)
    if binary:
        return done.stdout
    return (done.stderr + done.stdout).decode("utf-8", errors="replace")


def numbers(text: str, pattern: str) -> list[float]:
    out = []
    for value in re.findall(pattern, text):
        try:
            out.append(float(value))
        except ValueError:
            out.append(-90.0)
    return out


def probe(clip: str) -> dict:
    raw = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate:format=duration", "-of", "json", clip])
    data = json.loads(raw[raw.index("{"):])
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    rate = video.get("r_frame_rate", "0/1").split("/")
    return {
        "width": video.get("width"), "height": video.get("height"),
        "fps": round(float(rate[0]) / float(rate[1] or 1), 3) if float(rate[1] or 1) else None,
        "frames": int(video.get("nb_frames", 0) or 0), "seconds": round(float(data.get("format", {}).get("duration", 0)), 3),
        "video_codec": video.get("codec_name"), "audio_codec": audio.get("codec_name") if audio else None,
        "audio_rate": int(audio.get("sample_rate", 0)) if audio else None,
    }


def cuts(clip: str, threshold: float = 0.3) -> list[float]:
    text = run(["ffmpeg", "-hide_banner", "-i", clip, "-vf", f"select='gt(scene,{threshold})',showinfo", "-an", "-f", "null", "-"])
    return [round(v, 2) for v in numbers(text, r"pts_time:([\d.]+)")]


def near_black_frames(clip):
    # Inspect the full raster on every decoded frame, not contact-sheet thumbnails.
    result = subprocess.run(['ffmpeg','-nostdin','-hide_banner','-nostats','-xerror','-i',clip,
                             '-map','0:v:0','-vf','blackframe=amount=98:threshold=32','-f','null','-'],
                            capture_output=True, check=True, timeout=900)
    return [{'frame':int(n), 'seconds':float(t), 'percent':int(p)} for n,p,t in
            re.findall(r'frame:(\d+) pblack:(\d+) pts:-?\d+ t:([-\d.]+)',result.stderr.decode(errors='replace'))]


def motion(clip: str, fps: float) -> list[float]:
    """Median frame-to-frame difference for each second (0 to 255, on a small grey copy)."""
    text = run(["ffmpeg", "-hide_banner", "-nostats", "-i", clip, "-vf", "scale=320:-2,format=gray,tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-an", "-f", "null", "-"])
    values = numbers(text, r"YAVG=([\d.]+)")
    step = max(1, int(round(fps or 24)))
    return [round(statistics.median(values[i:i + step]), 2) for i in range(0, len(values), step) if values[i:i + step]]


def picture(clip: str) -> dict:
    text = run(["ffmpeg", "-hide_banner", "-nostats", "-i", clip, "-vf", "scale=640:-2,format=yuv420p,signalstats,metadata=print", "-an", "-f", "null", "-"])
    mean = lambda key: round(statistics.fmean(numbers(text, rf"lavfi\.signalstats\.{key}=([\d.]+)") or [0]), 1)  # noqa: E731
    low, high = mean("YLOW"), mean("YHIGH")
    return {"mean_luma": mean("YAVG"), "dark_10th": low, "bright_90th": high, "spread": round(high - low, 1), "saturation": mean("SATAVG")}


def sound(clip: str) -> dict:
    text = run(["ffmpeg", "-hide_banner", "-i", clip, "-af", "volumedetect", "-vn", "-f", "null", "-"])
    mean, peak = numbers(text, r"mean_volume: (-?[\d.]+|-inf)"), numbers(text, r"max_volume: (-?[\d.]+|-inf)")
    loud = run(["ffmpeg", "-hide_banner", "-nostats", "-i", clip, "-af", "ebur128", "-f", "null", "-"])
    integrated = numbers(loud, r"I:\s+(-?[\d.]+) LUFS")
    env = run(["ffmpeg", "-hide_banner", "-nostats", "-i", clip, "-af", "aresample=32000,asetnsamples=n=8000:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level", "-vn", "-f", "null", "-"])
    steps = numbers(env, r"RMS_level=(-?[\d.]+|-inf|nan)")
    events, start = [], None
    for index, level in enumerate(steps + [-90.0]):
        if level > LOUD and start is None:
            start = index * 0.25
        elif level <= LOUD and start is not None:
            events.append([start, index * 0.25])
            start = None
    bar = "".join("#" if v > -24 else "+" if v > -32 else "." if v > -44 else " " for v in steps)
    return {"mean_db": mean[0] if mean else None, "max_db": peak[0] if peak else None, "lufs": integrated[-1] if integrated else None,
            "events": events, "bar": bar}


def unavailable(reason: str) -> dict:
    return {"ok": False, "reason": reason}


def read_transcript(raw: bytes) -> dict:
    def text(value):
        # Also rejects isolated surrogate escapes and line breaks in checklist data.
        return isinstance(value, str) and bool(value.strip()) and value.isprintable()

    def time(value):
        return type(value) in (float, int) and 0 <= value <= sys.float_info.max

    def within_segment(t, segment, first):
        start = segment['start']
        if t > segment['end']: return False
        if t >= start: return True
        if not first: return False
        # First segment includes up to .3 s of preceding samples. Both timestamps
        # are independently printed to centiseconds: .315 and .015 can become .32 and .01.
        return start-t <= .3 or (t == round(t,2) and start == round(start,2) and round(start-t,2) <= .31)

    lines = raw.decode("utf-8").splitlines()
    if not lines:
        return unavailable("empty-output")
    if len(lines) != 1:
        return unavailable("invalid-output")
    data = json.loads(lines[0])
    if isinstance(data, dict):
        if data.get("ok") is False and text(data.get("reason")):
            return unavailable(data["reason"])
        segments = data.get("segments")
        if (data.get("ok") is True and text(data.get("engine")) and isinstance(segments, list) and all(
                isinstance(s, dict) and time(s.get("start")) and time(s.get("end")) and s["start"] <= s["end"] and
                text(s.get("text")) and isinstance(s.get("words"), list) and all(
                    isinstance(w, dict) and time(w.get("t")) and text(w.get("text")) for w in s["words"])
                and spoken_tokens(' '.join(w['text'] for w in s['words'])) == spoken_tokens(s['text'])
                and all(a['t'] <= b['t'] for a,b in zip(s['words'],s['words'][1:]))
                and all(within_segment(w['t'],s,i == 0) for w in s['words'])
                for i,s in enumerate(segments)) and all(a['end'] <= b['start'] for a,b in zip(segments,segments[1:]))):
            return data
    return unavailable("invalid-output")


def transcript(clip: str, disabled: bool, audio: bool) -> dict:
    if disabled:
        return unavailable("disabled")
    if not audio:
        return unavailable("no-audio-stream")
    override = os.environ.get("SEEDANCE_TRANSCRIBER")
    command = ["node", str(Path(__file__).with_name("transcribe.cjs"))]
    if override:
        interpreter = {".py": [sys.executable], ".js": ["node"], ".cjs": ["node"]}.get(Path(override).suffix.lower(), [])
        command = [*interpreter, override]
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            wav = os.path.join(folder, "audio.wav")
            extracted = subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-vn", "-ac", "1", "-ar", "16000",
                                        "-c:a", "pcm_s16le", wav], capture_output=True, timeout=120)
            if extracted.returncode:
                return unavailable("audio-extraction-failed")
            done = subprocess.run([*command, wav], capture_output=True, timeout=120)
            if done.returncode:
                return unavailable(f"transcriber-exited-{done.returncode}")
            return read_transcript(done.stdout)
    except subprocess.TimeoutExpired:
        return unavailable("timeout")
    except OSError:
        return unavailable("transcriber-unavailable")
    except (ValueError, RecursionError):
        return unavailable("invalid-output")


NUMBER_WORDS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety".split(),
                        [*range(21), *range(30, 100, 10)]))


def compound(tens, units):
    high, low = NUMBER_WORDS.get(tens, 0), NUMBER_WORDS.get(units, 0)
    if high >= 20 and high % 10 == 0 and 1 <= low <= 9:
        return str(high + low)
    return None


def normalised(words):
    """(normalised token, original text, first word time, source word count)."""
    # The recognizer can omit a space beside a digit in either representation.
    words = [(piece,t) for word,t in words for piece in re.split(r'(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)',word)]
    clean = [re.sub(r'[^\w-]', '', w.lower()) for w, _ in words]
    i = 0
    while i < len(words):
        start = i
        word = clean[i]
        i += 1
        parts = word.split('-')
        number = compound(*parts) if len(parts) == 2 else None
        if number is None and i < len(words):
            number = compound(word, clean[i])
            if number is not None:
                i += 1
        if number is not None:
            token = number
        elif re.fullmatch('[a-z]', word):
            while i < len(words) and re.fullmatch('[a-z]', clean[i]):
                i += 1
            token = ''.join(clean[start:i])
        else:
            word = word.replace('-', '')
            token = str(NUMBER_WORDS.get(word, word))
        if token:
            yield token, ' '.join(w for w, _ in words[start:i]), words[start][1], i - start


def spoken_tokens(line: str) -> list[str]:
    return [w[0] for w in normalised([(piece, None) for piece in line.split()])]


def timed_words(segment):
    return list(normalised([(piece, w['t']) for w in segment['words'] for piece in w['text'].split()]))


def alignment(line, segment, used, lo, hi):
    """Longest in-order match in this window; keep the positions to consume."""
    row = [()] * (hi - lo + 1)
    for word in line:
        previous, row = row, [()]
        for col, pos in enumerate(range(lo, hi)):
            best = max(row[-1], previous[col + 1], key=len)
            if pos not in used and word == segment[pos][0]:
                best = max(best, previous[col] + (pos,), key=len)
            row.append(best)
    return row[-1]


def line_match(line, segment, used):
    # First settings, not measured accuracy: 80% heard within 2x the line length,
    # 50% partly heard, and 0.75 seconds' tolerance either side of the planned start.
    positions = alignment(line, segment, used, 0, len(segment))
    score = len(positions) / len(line) if line else 0
    if score >= 0.8:
        for lo in range(len(segment)):
            if lo in used or segment[lo][0] not in line:
                continue
            hi, span = lo, 0
            while hi < len(segment) and span + segment[hi][3] <= 2 * len(line):
                span += segment[hi][3]
                hi += 1
            compact = alignment(line, segment, used, lo, hi)
            if len(compact) / len(line) >= 0.8:
                return 2, compact
    return (1 if score >= 0.5 else 0), positions


def written_starts(prompt: str) -> dict:
    starts = {}
    for block in scenefile.timed_blocks(prompt):
        spans = scenefile.ranges(block.text)
        for quote in scenefile.QUOTED.finditer(block.text):
            line = next(s.strip() for s in quote.groups() if s)
            start = next((s for s, _, pos in reversed(spans) if pos < quote.start()), block.start)
            starts.setdefault(line, []).append(start)
    return starts


def assign_words(script, segments, tokens):
    """Reserve each source position once; presentation stays in script order."""
    windows = []
    for i, segment in enumerate(segments):
        positions = [(i, k) for k in range(len(tokens[i]))]
        windows.append(positions)
        # First setting: join at most two neighbouring segments, less than 1.5 s apart.
        if i + 1 < len(segments) and segment['start'] <= segments[i + 1]['start'] < segment['end'] + 1.5:
            windows.append(positions + [(i + 1, k) for k in range(len(tokens[i + 1]))])
    lines = [spoken_tokens(text) for _, text in script]
    used, matches = set(), {}
    for index in sorted(range(len(lines)), key=lambda n: -len(lines[n])):
        best, selected = (0, 0), []
        for window in windows:
            segment = [tokens[i][k] for i, k in window]
            taken = {j for j, pos in enumerate(window) if pos in used}
            level, positions = line_match(lines[index], segment, taken)
            if level and (level, len(positions)) > best:
                best, selected = (level, len(positions)), [window[j] for j in positions]
        used.update(selected)
        matches[index] = best[0], selected[0] if selected else None
    return matches, used


def compare_speech(heard: dict, prompt: str | None, flags: list[str]) -> list[str]:
    if not heard["ok"]:
        return [f"No transcript: {heard['reason']}. Someone has to listen to this take."]
    segments = heard["segments"]
    rows = [f"- {s['start']:g}–{s['end']:g} s: {s['text']}" for s in segments] or ["No speech segments found."]
    if prompt is not None:
        script = scenefile.dialogue_script(prompt)
        starts = written_starts(prompt)
        tokens = [timed_words(s) for s in segments]
        if script and not segments:
            flags.append(f"the script has {len(script)} line(s) and no speech was heard")
        if segments and not script:
            flags.append("the script has no lines and speech was heard (the model can invent words: listen)")
        matches, used = assign_words(script, segments, tokens)
        latest = None
        for index, (speaker, line) in enumerate(script):
            planned = starts[line].pop(0) if starts.get(line) else None
            level, first = matches[index]
            status = ('not heard', 'partly heard', 'heard')[level]
            if status != "heard":
                flags.append(f'a scripted line was {status}: "{line}"')
            when = ""
            if status != "not heard":
                at = tokens[first[0]][first[1]][2]
                if latest is not None and at < latest[0]:
                    flags.append(f'lines were heard in another order than the script: "{line}" at {at:g} s comes before "{latest[1]}" at {latest[0]:g} s')
                else:
                    latest = at, line
                when = f" at {at:g} s"
                if planned is not None and abs(at - planned) > 0.75:
                    flags.append(f'"{line}" starts at {at:g} s; it is written for {planned:g} s')
            rows.append(f'- {speaker}: "{line}" — **{status}**{when}')
        for idx, segment in enumerate(tokens):
            leftover = [w for i, w in enumerate(segment) if (idx, i) not in used]
            if leftover:
                raw = ' '.join(w[1] for w in leftover)
                phrase = f'"{raw}" at {leftover[0][2]:g} s'
                rows.append(f'- **extra speech**: {phrase}')
                flags.append(f'speech was heard that is not in the script: {phrase}')
    return rows + ["", "The model has no speaker labels.",
                   "It can invent words on a clip without speech, so where the transcript and the script disagree someone has to listen."]


def grid(clip: str, at: float) -> list[int]:
    """Brightness of the frame at `at` seconds as nine cells, rows from the top."""
    raw = run(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", clip, "-frames:v", "1", "-vf", "scale=3:3:flags=area,format=gray", "-f", "rawvideo", "-"], binary=True)
    return list(raw[:9])


def nearest(value: float, pool: list[float]) -> float | None:
    return min(pool, key=lambda other: abs(other - value)) if pool else None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clip")
    parser.add_argument("--out", required=True)
    parser.add_argument("--prompt")
    parser.add_argument("--no-transcript", action="store_true", help="skip local speech recognition")
    args = parser.parse_args(argv)
    if not os.path.isfile(args.clip):
        print(f"no such clip: {args.clip}")
        return 2
    os.makedirs(args.out, exist_ok=True)
    facts = probe(args.clip)
    seconds = facts["seconds"]

    asked_seconds, asked_cuts, mids = None, [], []
    if args.prompt:
        with open(args.prompt, encoding="utf-8-sig") as handle:
            text = handle.read()
        asked_seconds, asked_cuts = scenefile.duration(text), scenefile.cut_times(text)
        mids = [(b.name, (b.start + b.end) / 2) for b in scenefile.timed_blocks(text) if b.start is not None]
    found_cuts = cuts(args.clip)
    # Stills come from the middle of each shot as it was delivered, so a late cut does not put a still in the wrong shot.
    edges = [0.0] + found_cuts + [seconds]
    shots = [(f"shot {i + 1}", (edges[i] + edges[i + 1]) / 2) for i in range(len(edges) - 1)]
    stills = shots if shots else mids or [("middle", seconds / 2)]

    rows = max(1, math.ceil(seconds * 4 / 8))
    run(["ffmpeg", "-v", "error", "-y", "-i", args.clip, "-vf", f"fps=4,scale=480:-2,tile=8x{rows}", "-frames:v", "1", "-update", "1", "-q:v", "3", os.path.join(args.out, "sheet.jpg")])
    run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.1", "-i", args.clip, "-frames:v", "1", "-update", "1", os.path.join(args.out, "last.png")])
    grids = []
    for index, (name, at) in enumerate(stills, 1):
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", args.clip, "-frames:v", "1", "-update", "1", os.path.join(args.out, f"still_{index}.png")])
        cells = grid(args.clip, at)
        if len(cells) == 9:
            grids.append({"shot": name, "at": round(at, 2), "cells": cells, "brightest": CELLS[cells.index(max(cells))]})

    moving, look, audio = motion(args.clip, facts["fps"] or 24), picture(args.clip), sound(args.clip) if facts["audio_codec"] else None

    audit_error = None
    dropouts = None
    try:
        dropouts = near_black_frames(args.clip)
    except subprocess.TimeoutExpired:
        audit_error = 'full-frame scan timed out'
    except (OSError,subprocess.CalledProcessError):
        audit_error = 'full-frame decode failed'
    flags = []
    if audit_error:
        flags.append(f'Dropout audit unavailable: {audit_error}. Check the source and FFmpeg, rerun in a fresh review folder, or inspect the full picture frame by frame before keeping it.')
    if dropouts:
        flags.append(f"{len(dropouts)} near-black frames; first at {dropouts[0]['seconds']:g} s. Check every flagged frame for intentional darkness or picture dropout.")
    if asked_seconds is not None and abs(seconds - asked_seconds) > 0.25:
        flags.append(f"length: {seconds:g} s delivered, {asked_seconds:g} s asked")
    if args.prompt:
        for cut in asked_cuts:
            got = nearest(cut, found_cuts)
            if got is None or abs(got - cut) > 1.5:
                flags.append(f"cut written at {cut:g} s was not found")
            elif abs(got - cut) > CUT_TOLERANCE:
                flags.append(f"cut written at {cut:g} s landed at {got:g} s ({got - cut:+.2f} s); re-derive the edit points from the clip")
        for cut in found_cuts:
            near = nearest(cut, asked_cuts)
            if near is None or abs(near - cut) > 1.5:
                flags.append(f"a cut at {cut:g} s was not asked for")
    for second, value in enumerate(moving):
        if value < FROZEN:
            flags.append(f"second {second}–{second + 1}: almost no movement ({value}); look for a frozen frame")
    if audio is None:
        flags.append("no audio track")
    elif audio["mean_db"] is not None and audio["mean_db"] < -60:
        flags.append("the audio is silent")

    heard = transcript(args.clip, args.no_transcript, audio is not None)
    heard_lines = compare_speech(heard, text if args.prompt else None, flags)
    measures = {"sha256": clip_sha256(args.clip), "transcript": heard, "clip": os.path.basename(args.clip), "facts": facts, "asked": {"seconds": asked_seconds, "cuts": asked_cuts},
                "cuts": found_cuts, "near_black_frames": dropouts, "dropout_audit_error": audit_error, "motion_per_second": moving, "picture": look, "sound": audio, "brightness": grids, "flags": flags}
    with open(os.path.join(args.out, "measures.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(measures, handle, indent=1)

    lines = [f"# Review · {os.path.basename(args.clip)}", "", "## Measured", "",
             f"- **File:** {facts['width']}x{facts['height']}, {facts['fps']:g} fps, {facts['frames']} frames, {seconds:g} s, {facts['video_codec']}" + (f", audio {facts['audio_codec']} {facts['audio_rate']} Hz" if facts["audio_codec"] else ", no audio"),
             f"- **Cuts found:** {', '.join(f'{c:g}' for c in found_cuts) or 'none'}" + (f" (written: {', '.join(f'{c:g}' for c in asked_cuts) or 'none'})" if args.prompt else ""),
             f"- **Movement per second:** {' '.join(f'{v:g}' for v in moving)}",
             f"- **Picture:** mean brightness {look['mean_luma']}, dark tenth {look['dark_10th']}, bright tenth {look['bright_90th']}, spread {look['spread']}, saturation {look['saturation']}"]
    if audio:
        lines.append(f"- **Sound:** mean {audio['mean_db']} dB, peak {audio['max_db']} dB, {audio['lufs']} LUFS; sound events (s): " + (", ".join(f"{a:g}–{b:g}" for a, b in audio["events"]) or "none"))
        lines.append(f"- **Level, a character per quarter second:** `|{audio['bar']}|`")
    for item in grids:
        c = item["cells"]
        lines.append(f"- **Brightest part of the frame, {item['shot']} at {item['at']:g} s:** {item['brightest']} (rows from the top: {c[0]} {c[1]} {c[2]} / {c[3]} {c[4]} {c[5]} / {c[6]} {c[7]} {c[8]})")
    lines += ["", "## Heard (a machine's transcript)", "", *heard_lines]
    lines += ["", "## Flags from the measurements", ""] + ([f"- {flag}" for flag in flags] or ["- none"])
    by_eye = [
        "Identity: is it the person on the character sheet in every shot (face, hair, the two identifying details, wardrobe)?",
        "Location: does the room match the plate (layout, furniture, materials)?",
        "Action: did every written action happen, once, in order? Anything dropped or invented?",
        "Light: is the face the brightest part of the frame (compare with the brightness lines above)? Is the shadow side dark but readable? Is every visible light source one the lighting block allows? Is the light the same across the cuts? Did a second light arrive on its action, not before?",
        "Camera: did it do what was written (locked, or the one move)?",
        "Acting: does each beat read as written, without overacting?",
        "Artifacts: hands, teeth, eyes, glows, text, extra people, a face that changes within the clip?",
        "Space for the overlay: is the reserved area clear in every shot?",
    ]
    by_ear = [
        "Speech: were the lines spoken exactly as written, once each, by the right voice? Any extra words? Say who listened. Compare with the machine transcript above.",
        "Other sound: any music, echo or bubbling that was not asked for?",
    ]
    lines += ["", "## To answer by looking (sheet.jpg, the stills, last.png)", "",
              "Write each answer on its Answer line. The take counts as reviewed only when no Answer and no Verdict is blank.", ""]
    for number, question in enumerate(by_eye, 1):
        lines += [f"{number}. {question}", "   Answer: ", ""]
    lines += ["## To answer by listening", ""]
    for number, question in enumerate(by_ear, len(by_eye) + 1):
        lines += [f"{number}. {question}", "   Answer: ", ""]
    lines += ["## Verdict", "",
              "One of: use whole / use from a to b seconds / retake (name the one sentence to change) / drop.", "",
              "Verdict: ", ""]
    with open(os.path.join(args.out, "review.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines))
    print("\n".join(lines[2:lines.index("## To answer by looking (sheet.jpg, the stills, last.png)")]))
    print(f"saved in {args.out}: sheet.jpg, last.png, {len(stills)} still(s), measures.json, review.md")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
