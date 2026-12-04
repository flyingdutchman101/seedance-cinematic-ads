"""Measure a generated clip and lay out its review.

    python review_clip.py CLIP.mp4 --out FOLDER [--prompt SCENE.txt]

Writes into FOLDER:
    sheet.jpg        four frames a second, to read the whole clip at a glance
    last.png         the last frame
    still_N.png      one frame from the middle of each written segment
    measures.json    everything measured
    review.md        the measured facts, the machine's flags, and the checklist
                     that has to be answered by looking and listening

With --prompt, the clip is compared with what the scene asked for: its length
and where its cuts were written. Needs ffmpeg and ffprobe.

The measurements cannot tell whether the face matches the sheet, whether the
light is right, or what was said. review.md lists those as open questions; a
take is not reviewed until they are answered.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenefile  # noqa: E402

CUT_TOLERANCE = 0.35        # seconds between a written cut and a detected one before it is flagged
FROZEN = 0.15               # mean frame difference under which a second looks like a still frame
LOUD = -28.0                # dB, above which a quarter second counts as a sound event
CELLS = ["top left", "top centre", "top right", "middle left", "centre", "middle right", "bottom left", "bottom centre", "bottom right"]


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

    flags = []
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

    measures = {"clip": os.path.basename(args.clip), "facts": facts, "asked": {"seconds": asked_seconds, "cuts": asked_cuts},
                "cuts": found_cuts, "motion_per_second": moving, "picture": look, "sound": audio, "brightness": grids, "flags": flags}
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
        "Speech: were the lines spoken exactly as written, once each, by the right voice? Any extra words? Say who listened.",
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
