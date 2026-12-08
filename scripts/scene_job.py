"""Quote, send and collect one take of one scene, with a record of every step.

    python scene_job.py upload  --film FILM.json [--scene ID]
    python scene_job.py quote   --film FILM.json --scene ID [--draft | --from-take N]
    python scene_job.py approve --film FILM.json --scene ID --take N --by "who, when, their words"
    python scene_job.py submit  --film FILM.json --scene ID --take N
    python scene_job.py collect --film FILM.json --scene ID --take N

The DSHProxy folder comes from --dshproxy or the DSHPROXY_ROOT environment
variable. It must be a build that has scene jobs (video upload, --reference).

What this script enforces, so that it does not rest on anyone's memory:

  * Nothing is uploaded, quoted or sent until the film's gates pass
    (film.py status --require ...).
  * A quote is tied to the exact prompt text, references and settings.
  * A take is sent only when an approval is recorded for that same quote,
    and the spending cap is the quoted amount.
  * A take is sent once. If a send was started and its outcome is not known,
    the take is closed: check the Krea history; this script will not resend.
  * The next take is not sent while an earlier paid take is still waiting to
    be collected and reviewed.

What it cannot know is whether a person really approved. `approve` records
what the user said; ask them first, with the quote in front of them.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import ROUND_CEILING, Decimal
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import film as gates  # noqa: E402
import scenefile  # noqa: E402
import voice_reference  # noqa: E402

MODEL, ROUTE = "seedance-2.5", "krea"
BAD_JOB = "The take's record does not describe a job this script makes. Nothing was sent."
QUOTE_MINUTES = 60
UNSUPPORTED_FINISH = ("This DSHProxy cannot finish a draft, or is older than the change that prices a finish by the draft's length. "
                      "Update DSHProxy to a build whose video command takes --finish with --duration. Nothing was sent.")
BRIDGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "krea_bridge.cjs")
# After these answers nothing was sent. Any other failure of a send leaves the outcome unknown.
NOT_SENT = {"KREA_LOGIN_REQUIRED", "KREA_REFUSED", "KREA_BAD_REQUEST", "VIDEO_UNKNOWN_MODEL", "VIDEO_OVER_CAP"}


class Stop(Exception):
    """A refusal with a sentence for the person reading it."""


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: str):
    with open(path, encoding="utf-8-sig") as handle:
        return json.load(handle)


def write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)


def dshproxy_root(args) -> str:
    root = args.dshproxy or os.environ.get("DSHPROXY_ROOT", "")
    command = os.path.join(root, "src", "video", "command.js") if root else ""
    if not root or not os.path.isfile(command):
        raise Stop("No DSHProxy folder: pass --dshproxy PATH or set DSHPROXY_ROOT to a checkout that has src/video/command.js.")
    with open(command, encoding="utf-8") as handle:
        if "video upload krea" not in handle.read():
            raise Stop("This DSHProxy build has no scene jobs (no 'video upload krea'). Use the build with the krea-scene-jobs change.")
    return root


def bridge(root: str, command: list[str], timeout: int = 180) -> dict:
    """One DSHProxy video command. Returns {"ok": True, "data": ...} or {"ok": False, "code", "message"}."""
    try:
        done = subprocess.run(["node", BRIDGE], input=json.dumps({"root": root, "args": command}),
                              capture_output=True, text=True, encoding="utf-8", timeout=timeout)
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError) as error:
        return {"ok": False, "code": "", "message": f"the bridge gave no answer ({type(error).__name__})"}


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load(args):
    movie = gates.Film(args.film)
    scene = movie.scene(args.scene) if getattr(args, "scene", None) else None
    if getattr(args, "scene", None) and scene is None:
        raise Stop(f"No scene {args.scene!r} in {args.film}.")
    return movie, scene


def take_folder(movie, scene_id: str, number: int) -> str:
    return os.path.join(movie.root, "runs", scene_id, f"take{number}")


def closed(folder: str) -> bool:
    """A take that was sent, or whose send was started, takes no new quote, approval or send."""
    return any(os.path.isfile(os.path.join(folder, name)) for name in ("submit_started.json", "job.json"))


def waiting_for_review(movie) -> list[str]:
    """Takes that were sent and are not yet collected and reviewed. The next paid take waits for them."""
    out = []
    for item in gates.objects(movie.data, "scenes"):
        for number, folder in movie.takes(item.get("id", "")):
            if not closed(folder):
                continue
            state = gates.take_state(folder)
            done = (state.startswith("completed") and "reviewed:" in state) or "nothing to review" in state or "the user checked" in state
            if not done:
                out.append(f"{item.get('id')} take {number} ({state})")
    return out


def cap_of(units) -> str:
    """The quoted amount rounded up to a hundredth of a unit, and never above that."""
    return str(Decimal(str(units)).quantize(Decimal("0.01"), rounding=ROUND_CEILING))


def uploads_path(movie) -> str:
    return os.path.join(movie.root, "runs", "uploads.json")


def uploaded(movie) -> dict:
    path = uploads_path(movie)
    return read_json(path) if os.path.isfile(path) else {}


class AudioRef(NamedTuple):
    url: str
    digest: str
    character: str


def voice_inputs(movie, scene):
    """Resolve voices in scene reference order, not casting or dialogue order."""
    found = []
    total = Decimal(0)
    for ref in gates.refs_of(scene):
        kind, _, ident = ref.partition(':')
        actor = movie.character(ident) if kind == 'character' else None
        if not actor or 'voice' not in actor:
            continue
        try:
            path, seconds, _ = voice_reference.inspect_voice(movie, actor)
        except (ValueError, OSError) as error:
            raise Stop(f'{ident}: {error}') from None
        found.append((ident, str(path), seconds))
        total += seconds
    if len(found) > 3:
        raise Stop(f"{scene['id']}: choose at most three voice references.")
    if total > 30:
        raise Stop(f"{scene['id']}: shorten the voice references to 30 seconds in total.")
    return found


def voice_files(movie, scene):
    return [(ident, path) for ident, path, _ in voice_inputs(movie, scene)]


def show_voices(movie, voices, settings):
    label = 'Voice reused from the draft' if 'finish' in settings else 'Voice sent with this take'
    for ident, path, seconds in voices:
        name = os.path.relpath(path, movie.root).replace(os.sep, '/')
        print(f'{label} for {ident}: {name} ({seconds.normalize():f} s).')


def require_audio_support(root):
    with open(os.path.join(root, 'src', 'video', 'command.js'), encoding='utf-8') as handle:
        if '--reference-audio' not in handle.read():
            raise Stop('This DSHProxy cannot send a voice reference. Update it or remove the voice keys and approve the sheets gate again.')


def reference_urls(movie, scene) -> list[str]:
    """The uploaded URL of each reference of a scene, in order; refuses when one is missing or stale."""
    return [ref[0] for ref in references_of(movie, scene)]


def recorded_url(entry, audio=False):
    # Use the same WHATWG URL checks as image jobs. Import here because that driver uses this one.
    from image_job import style_address, Stop as ImageStop
    url = entry.get('url') if isinstance(entry, dict) else None
    try:
        style_address(url)
        if audio and not all(s.lower().endswith(('.wav', '.mp3')) for s in (url, urllib.parse.urlsplit(url).path)):
            raise ImageStop('Wrong audio suffix.')
    except ImageStop:
        raise Stop('The saved upload address is stale. Run upload again.') from None
    return url


def references_of(movie, scene) -> list[tuple[str, str] | AudioRef]:
    """Image (URL, hash) pairs, then voice (URL, hash, character) triples for the fingerprint."""
    known, urls = uploaded(movie), []
    for label, path in movie.reference_files(scene):
        if not path or not os.path.isfile(path):
            raise Stop(f"The reference {label} has no file on disk.")
        digest = sha256_file(path)
        entry = known.get(digest)
        if not entry:
            raise Stop(f"{os.path.basename(path)} ({label}) is not uploaded, or changed since it was. Run: scene_job.py upload --film ... --scene {scene['id']}")
        urls.append((recorded_url(entry), digest))
    audio_urls = set()
    for ident, path in voice_files(movie, scene):
        digest = sha256_file(path)
        if digest not in known:
            raise Stop(f'{ident}: the voice is not uploaded or changed. Run upload again.')
        url = recorded_url(known[digest], audio=True)
        if url in audio_urls:
            raise Stop('Choose a different voice recording for each character. An audio address can be used only once.')
        audio_urls.add(url)
        urls.append(AudioRef(url, digest, ident))
    return urls


def draft_source(movie, scene, number, body, refs) -> dict:
    folder = take_folder(movie, scene['id'], number)

    def record(name):
        try:
            value = read_json(os.path.join(folder, name))
        except (OSError, ValueError):
            value = None
        return value if isinstance(value, dict) else {}

    job, quote, status = record('job.json'), record('quote.json'), record('status.json')
    if not gates.words_of(job.get('id')) or job.get('settings') != {'draft': True} or job['settings']['draft'] is not True:
        raise Stop('Pick a sent draft of this scene, or draft again.')
    if status.get('status') != 'completed' or status.get('id') != job['id']:
        raise Stop('Collect the completed draft before finishing it.')
    if ', reviewed:' not in gates.take_state(folder):
        raise Stop('Complete the review and ask the user to pick a draft.')
    try:
        sent = datetime.datetime.strptime(job['at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
        age = datetime.datetime.now(datetime.timezone.utc) - sent
    except (KeyError, TypeError, ValueError):
        raise Stop('The sent time is missing or unreadable; draft again.') from None
    if not datetime.timedelta() <= age < datetime.timedelta(days=7):
        raise Stop('Only drafts sent less than seven days ago can be finished; draft again.')
    if (quote.get('settings') != job['settings'] or job.get('seconds') != scene['seconds'] or
            quote.get('fingerprint') != fingerprint(body, refs, job['settings'], job['seconds'])):
        raise Stop('The scene no longer matches the picked draft; draft again.')
    return {'from_take': number, 'job_id': job['id']}


def keeper_settings(movie, scene, resolution, source, body, refs) -> dict:
    keeper = movie.data.get('keeper')
    if not isinstance(keeper, dict) or resolution is not None and resolution != keeper.get('resolution'):
        raise Stop("The keeper resolution is the user's choice, asked at the start of the project. Change it in the manifest and approve the brief gate again.")
    settings = {'resolution': keeper.get('resolution')}
    if keeper.get('mode') == 'finish-draft':
        if source is None:
            raise Stop('Use --from-take N to name the reviewed draft the user picked.')
        settings['finish'] = draft_source(movie, scene, source, body, refs)
    elif keeper.get('mode') != 'new-take' or source is not None:
        raise Stop('For new-take, omit --from-take. To finish a draft, change the choice at the brief gate.')
    return settings


def job_kind(movie, scene, settings, body, refs) -> str:
    """Check a recorded job against the current choice and, for a finish, the picked draft."""
    if not isinstance(settings, dict):
        raise Stop(BAD_JOB)
    keys = set(settings)
    if keys == {'draft'} and settings['draft'] is True:
        return 'draft'
    keeper = movie.data.get('keeper')
    resolution = settings.get('resolution')
    if not isinstance(keeper, dict) or resolution != keeper.get('resolution'):
        raise Stop(BAD_JOB)
    if keys == {'resolution'} and keeper.get('mode') == 'new-take' and keeper.get('resolution') in ('480p', '720p', '1080p'):
        return 'new-take'
    if keys == {'finish', 'resolution'} and keeper.get('mode') == 'finish-draft' and keeper.get('resolution') in ('1080p', '4k'):
        source = settings['finish']
        if (isinstance(source, dict) and set(source) == {'from_take', 'job_id'} and
                type(source['from_take']) is int and source['from_take'] > 0 and gates.words_of(source['job_id'])):
            try:
                draft = draft_source(movie, scene, source['from_take'], body, refs)
            except Stop as stop:
                raise Stop(f'{BAD_JOB} {stop}') from None
            if source['job_id'] != draft['job_id']:
                raise Stop(f'{BAD_JOB} The picked draft no longer matches this quote.')
            return 'finish'
    raise Stop(BAD_JOB)


def job_options(movie, scene, settings, body, refs) -> list[str]:
    kind = job_kind(movie, scene, settings, body, refs)
    if kind == 'finish':
        return ["--finish", settings["finish"]["job_id"], "--resolution", settings["resolution"], "--duration", str(int(scene["seconds"]))]
    options = ["--duration", str(int(scene["seconds"]))]
    for ref in refs:
        options += ['--reference-audio' if isinstance(ref, AudioRef) else '--reference', ref[0]]
    options += ["--draft"] if kind == "draft" else ["--resolution", settings["resolution"]]
    return options


def prompt_body(movie, scene) -> str:
    with open(movie.file(scene["prompt"]), encoding="utf-8-sig") as handle:
        return scenefile.split(handle.read())[1]


def fingerprint(body: str, references: list[tuple[str, str] | AudioRef], settings: dict, seconds) -> str:
    """What a quote and an approval are bound to: the prompt text, each reference's address and content, the settings and the length."""
    return hashlib.sha256(json.dumps([body, [list(r) for r in references], settings, seconds], sort_keys=True).encode("utf-8")).hexdigest()


def cmd_upload(args) -> int:
    movie, scene = load(args)
    if scene is None and any(ref.startswith('blocking:') for item in gates.objects(movie.data,'scenes') for ref in gates.refs_of(item)):
        raise Stop('Nothing uploaded: name the scene with --scene ID and obtain consent for its ordered references, including the blocking sketch.')
    blocked = gates.first_blocked(movie, "plates", scene["id"] if scene else None)
    if blocked:
        raise Stop(f"Nothing uploaded: {blocked}")
    root = dshproxy_root(args)
    scenes = [scene] if scene else movie.data.get("scenes", [])
    voices = [voice_files(movie, item) for item in scenes]
    if any(voices):
        require_audio_support(root)
    known = uploaded(movie)
    for item, audio in zip(scenes, voices):
        for label, path in movie.reference_files(item) + audio:
            if not path or not os.path.isfile(path):
                raise Stop(f"The reference {label} of {item['id']} has no file on disk.")
            digest = sha256_file(path)
            if digest in known:
                try:
                    recorded_url(known[digest], audio=(label, path) in audio)
                except Stop:
                    pass  # Replace the stale entry only after a successful upload.
                else:
                    print(f"already uploaded: {os.path.basename(path)}")
                    continue
            proof = ['--sha256', digest] if (label, path) in audio or label.startswith('blocking:') else []
            answer = bridge(root, ["upload", ROUTE, os.path.abspath(path), *proof])
            if not answer.get("ok"):
                raise Stop(f"Upload of {os.path.basename(path)} was refused ({answer.get('code')}): {answer.get('message')}")
            known[digest] = {"file": os.path.relpath(path, movie.root), "url": answer["data"]["assetUrl"], "at": now()}
            write_json(uploads_path(movie), known)
            print(f"uploaded: {os.path.basename(path)}")
    return 0


def cmd_quote(args) -> int:
    movie, scene = load(args)
    voices = voice_inputs(movie, scene)
    blocked = gates.first_blocked(movie, "prompts", scene["id"])
    if blocked:
        raise Stop(f"No quote: {blocked}")
    root = dshproxy_root(args)
    if args.draft and args.from_take is not None:
        raise Stop('Use --from-take only for a keeper, not with --draft.')
    body = prompt_body(movie, scene)
    if voices and args.from_take is None:
        require_audio_support(root)
    named = set(re.findall(r'@Audio\d+', body))
    needed = {f'@Audio{i}' for i in range(1, len(voices)+1)}
    if needed - named:
        raise Stop(f"Add {', '.join(sorted(needed - named))} to the prompt and say whose voice each is.")
    if named - needed:
        raise Stop(f"Remove {', '.join(sorted(named - needed))} from the prompt; no voice is sent for it.")
    try:
        refs = references_of(movie, scene)
    except Stop as stop:
        if args.from_take is not None:
            raise Stop(f'{stop} If the scene changed, draft again.') from None
        raise
    settings = {'draft': True} if args.draft else keeper_settings(movie, scene, args.resolution, args.from_take, body, refs)
    urls = [ref[0] for ref in refs]
    takes = movie.takes(scene["id"])
    open_take = next((n for n, folder in takes if not closed(folder)), None)
    number = open_take if open_take is not None else (takes[-1][0] + 1 if takes else 1)
    prompt = [] if "finish" in settings else ["--prompt", body]
    answer = bridge(root, ["quote", MODEL, ROUTE, *prompt, *job_options(movie, scene, settings, body, refs)])
    if not answer.get("ok"):
        if "finish" in settings and answer.get("code") == "KREA_BAD_REQUEST":
            raise Stop(UNSUPPORTED_FINISH)
        raise Stop(f"The quote was refused ({answer.get('code')}): {answer.get('message')}. Nothing was generated or charged.")
    data = answer["data"]
    folder = take_folder(movie, scene["id"], number)
    for stale in ("approval.json",):
        if os.path.isfile(os.path.join(folder, stale)):
            os.remove(os.path.join(folder, stale))
    quote = {
        "scene": scene["id"], "take": number, "at": now(), "model": MODEL, "route": ROUTE, "seconds": scene["seconds"],
        "settings": settings, "references": urls, "prompt_file": scene["prompt"], "prompt_bytes": len(body.encode("utf-8")),
        "fingerprint": fingerprint(body, refs, settings, scene["seconds"]),
        "units": data.get("compute_units"), "estimated": data.get("is_estimated"),
        "available_units": data.get("available_compute_units"), "affordable": data.get("affordable"),
    }
    write_json(os.path.join(folder, "quote.json"), quote)
    what = "draft (480p)" if settings.get("draft") else settings["resolution"]
    if 'finish' in settings:
        what += f" (finish of draft take {settings['finish']['from_take']})"
    print(f"{scene['id']} take {number}: {quote['units']} compute units for {scene['seconds']} s at {what}"
          f"{' (estimate)' if quote['estimated'] else ''}; {quote['available_units']} available; affordable: {quote['affordable']}")
    show_voices(movie, voices, settings)
    print("Nothing was generated or charged. Show this to the user and ask before `approve` and `submit`.")
    return 0


def checked_quote(movie, scene, number: int) -> tuple[dict, str, list[str], list[str]]:
    """The take's quote, if it still describes the prompt, references and settings on disk."""
    folder = take_folder(movie, scene["id"], number)
    path = os.path.join(folder, "quote.json")
    if not os.path.isfile(path):
        raise Stop(f"Take {number} of {scene['id']} has no quote. Run `quote` first.")
    quote = read_json(path)
    refs, body = references_of(movie, scene), prompt_body(movie, scene)
    options = job_options(movie, scene, quote.get('settings') if isinstance(quote, dict) else None, body, refs)
    if quote.get("fingerprint") != fingerprint(body, refs, quote.get("settings", {}), scene["seconds"]):
        raise Stop("The prompt, the references or the settings changed since the quote. Quote again and ask again.")
    if not isinstance(quote.get("units"), (int, float)) or quote["units"] <= 0 or quote.get("affordable") is not True:
        raise Stop("The quote has no usable amount, or the balance does not cover it.")
    return quote, body, options, [ref[0] for ref in refs]


def quote_time(quote):
    try:
        return datetime.datetime.strptime(quote['at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    except (ValueError, KeyError, TypeError):
        raise Stop('The quote time is missing or unreadable. Quote again and ask again.') from None


def cmd_approve(args) -> int:
    movie, scene = load(args)
    if not args.by.strip():
        raise Stop("Record who approved, when, and their words.")
    quote, _, _, _ = checked_quote(movie, scene, args.take)
    folder = take_folder(movie, scene["id"], args.take)
    if closed(folder):
        raise Stop("This take was already sent, or a send of it was started. A new take needs a new quote.")
    quote_time(quote)
    show_voices(movie, voice_inputs(movie, scene), quote['settings'])
    approval = {"by": args.by.strip(), "at": now(), "take": args.take, "quote_at": quote["at"],
                "fingerprint": quote["fingerprint"], "units": quote["units"]}
    write_json(os.path.join(folder, "approval.json"), approval)
    print(f"recorded: {scene['id']} take {args.take}, {quote['units']} units, approved by: {args.by.strip()}")
    return 0


def check_approval_binding(approval, quote, take):
    if (not isinstance(approval, dict) or type(approval.get('take')) is not int or
            approval['take'] != quote.get('take') or approval['take'] != take or
            not gates.words_of(quote.get('at')) or approval.get('quote_at') != quote['at']):
        raise Stop('This approval does not identify this take and quote; show the quote and run `approve` again.')


def cmd_submit(args) -> int:
    movie, scene = load(args)
    blocked = gates.first_blocked(movie, "prompts", scene["id"])
    if blocked:
        raise Stop(f"Not sent: {blocked}")
    folder = take_folder(movie, scene["id"], args.take)
    if os.path.isfile(os.path.join(folder, "job.json")):
        raise Stop(f"Take {args.take} was already sent (job.json exists). Nothing was sent now.")
    if not os.path.isfile(os.path.join(folder, "quote.json")):
        raise Stop(f"Take {args.take} of {scene['id']} has no quote. Run `quote` first.")
    # The claim: created only if it does not exist yet, so two sends started together cannot both go on.
    claim = os.path.join(folder, "submit_started.json")
    try:
        handle = os.open(claim, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise Stop("Another send of this take is in progress, or one was started and its outcome is not known. "
                   "Check the Krea history. Nothing was sent now.") from None
    with os.fdopen(handle, "w", encoding="utf-8") as started:
        json.dump({"at": now(), "state": "checking"}, started)
    try:
        quote, body, options, urls = checked_quote(movie, scene, args.take)
        approval_path = os.path.join(folder, "approval.json")
        if not os.path.isfile(approval_path):
            raise Stop("No approval is recorded for this take. Show the quote to the user, then `approve`.")
        approval = read_json(approval_path)
        asked = quote_time(quote)
        if (datetime.datetime.now(datetime.timezone.utc) - asked).total_seconds() > QUOTE_MINUTES * 60:
            raise Stop(f"The quote is older than {QUOTE_MINUTES} minutes. Quote again and ask again.")
        check_approval_binding(approval, quote, args.take)
        if approval.get("fingerprint") != quote["fingerprint"] or approval.get("units") != quote["units"]:
            raise Stop("The approval is for a different quote. Ask again.")
        pending = [item for item in waiting_for_review(movie) if not item.startswith(f"{scene['id']} take {args.take} ")]
        if pending:
            raise Stop("Not sent: collect and review what was already paid for first: " + "; ".join(pending))
        root = dshproxy_root(args)
        if '--reference-audio' in options:
            require_audio_support(root)
    except Stop:
        os.remove(claim)        # nothing was sent; the take stays open
        raise
    cap = cap_of(quote["units"])
    # From here on, whatever happens, the take stays closed unless Krea says it sent nothing.
    write_json(claim, {"at": now(), "cap": cap, "fingerprint": quote["fingerprint"]})
    prompt = [] if "finish" in quote["settings"] else [body]
    answer = bridge(root, ["submit", MODEL, ROUTE, "--max-units", cap, "--confirm-charge", *options, *prompt], timeout=240)
    if not answer.get("ok"):
        if answer.get("code") in NOT_SENT:
            os.remove(claim)
            if "finish" in quote["settings"] and answer.get("code") == "KREA_BAD_REQUEST":
                raise Stop(UNSUPPORTED_FINISH)
            raise Stop(f"Not sent ({answer.get('code')}): {answer.get('message')}. Nothing was charged.")
        write_json(os.path.join(folder, "submit_started.json"), {"at": now(), "cap": cap, "fingerprint": quote["fingerprint"], "outcome": "unknown", "code": answer.get("code"), "message": answer.get("message")})
        raise Stop("OUTCOME UNKNOWN. The job may have been sent. Do not send again: ask the user to check their Krea history.")
    data = answer["data"]
    write_json(os.path.join(folder, "job.json"), {"id": data.get("id"), "status": data.get("status"), "at": now(), "cap": cap, "units_quoted": quote["units"],
                                                 "settings": quote["settings"], "seconds": scene["seconds"], "references": urls, "approved_by": approval["by"]})
    print(f"sent once: {scene['id']} take {args.take}, job {data.get('id')}, status {data.get('status')}, cap {cap} units")
    return 0


def download(url: str, target: str) -> None:
    if urllib.parse.urlparse(str(url)).scheme != "https":
        raise Stop("The clip's address is not https; not downloaded. The job itself is finished.")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part = target + ".part"
    try:
        with urllib.request.urlopen(url, timeout=300) as response, open(part, "wb") as handle:  # noqa: S310 (https only, checked above)
            for chunk in iter(lambda: response.read(1 << 20), b""):
                handle.write(chunk)
        os.replace(part, target)
    except (urllib.error.URLError, OSError) as error:
        if os.path.exists(part):
            os.remove(part)
        raise Stop(f"The clip could not be downloaded ({type(error).__name__}). The job is finished and paid; run `collect` again.") from None


def clip_quality(settings):
    """Filename-safe label from a completed job, independent of today's keeper choice."""
    if isinstance(settings, dict):
        if set(settings) == {'draft'} and settings['draft'] is True:
            return 'draft480p'
        if set(settings) in ({'resolution'}, {'resolution', 'finish'}) and settings['resolution'] in ('480p', '720p', '1080p', '4k'):
            return settings['resolution']
    raise Stop(BAD_JOB)


def cmd_collect(args) -> int:
    movie, scene = load(args)
    folder = take_folder(movie, scene["id"], args.take)
    if not os.path.isfile(os.path.join(folder, "job.json")):
        raise Stop("This take has no job. Nothing to collect.")
    job = read_json(os.path.join(folder, "job.json"))
    what = clip_quality(job.get('settings') if isinstance(job, dict) else None)
    code = movie.data.get('code', 'FILM')
    if not gates.IDENT.fullmatch(gates.words_of(code)) or not gates.IDENT.fullmatch(scene['id']):
        raise Stop('The film or scene code cannot be used in a clip name.')
    root = dshproxy_root(args)
    started, last = time.time(), None
    while True:
        answer = bridge(root, ["status", MODEL, ROUTE, job["id"]])
        if answer.get("ok"):
            state = answer["data"].get("status")
            if state != last:
                print(f"{int(time.time() - started)} s: {state}")
                last = state
            if state in ("completed", "failed", "cancelled"):
                record = {"id": job["id"], "status": state, "at": now()}
                if state == "completed":
                    record["output_url"] = answer["data"].get("outputUrl")
                    name = f"{code}_{scene['id']}_take{args.take}_{what}.mp4"
                    target = os.path.join(movie.root, "clips", name)
                    if not args.no_download and record["output_url"]:
                        if os.path.isfile(target):
                            print(f"already saved: clips/{name}")
                        else:
                            download(record["output_url"], target)
                            print(f"saved: clips/{name}")
                        record["clip"] = f"clips/{name}"
                write_json(os.path.join(folder, "status.json"), record)
                return 0 if state == "completed" else 1
        else:
            print(f"{int(time.time() - started)} s: the status check failed ({answer.get('code')}); the job itself is not affected")
        if time.time() - started > args.minutes * 60:
            raise Stop(f"Not finished after {args.minutes} minutes. The job is still running; run `collect` again later. Do not send it again.")
        time.sleep(args.interval)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dshproxy", help="the DSHProxy folder; default: the DSHPROXY_ROOT environment variable")
    sub = parser.add_subparsers(dest="command", required=True)
    def common(name, scene_required=True, take=False):
        p = sub.add_parser(name)
        p.add_argument("--film", required=True)
        p.add_argument("--scene", required=scene_required)
        if take:
            p.add_argument("--take", type=int, required=True)
        p.add_argument("--dshproxy", dest="dshproxy_late", help=argparse.SUPPRESS)
        return p
    common("upload", scene_required=False)
    quote = common("quote")
    kind = quote.add_mutually_exclusive_group()
    kind.add_argument("--draft", action="store_true", help="Krea's 480p draft, to test a prompt cheaply")
    kind.add_argument("--resolution", help="must match the user's choice recorded at the brief gate")
    quote.add_argument("--from-take", type=int, help="the reviewed draft to finish")
    approve = common("approve", take=True)
    approve.add_argument("--by", required=True, help='who approved, when, and their words')
    common("submit", take=True)
    collect = common("collect", take=True)
    collect.add_argument("--minutes", type=float, default=20)
    collect.add_argument("--interval", type=float, default=20)
    collect.add_argument("--no-download", action="store_true")
    args = parser.parse_args(argv)
    args.dshproxy = args.dshproxy or getattr(args, "dshproxy_late", None)
    try:
        return {"upload": cmd_upload, "quote": cmd_quote, "approve": cmd_approve, "submit": cmd_submit, "collect": cmd_collect}[args.command](args)
    except Stop as stop:
        print(f"STOPPED: {stop}")
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
