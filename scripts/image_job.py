"""Upload, quote, approve, submit once or collect a Seedream sheet or plate."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from http.client import HTTPException
import tempfile
import urllib.parse
import urllib.request

import film
import scene_job as jobs
from scene_job import Stop


MODEL, ROUTE = 'seedream-5.5', 'krea'


def contained(movie, name):
    path = movie.file(name)
    if not path or not Path(path).resolve().is_relative_to(Path(movie.root).resolve()):
        raise Stop('Use a path inside the film folder.')
    return Path(path)


# DSHProxy uses the WHATWG URL parser. Python's urlsplit does not recognise all
# of its rewrites (including encoded dot segments). Never transform the address.
CHECK_STYLE = """
const text = require('node:fs').readFileSync(0, 'utf8');
try {
  const u = new URL(text);
  process.exitCode = u.href === text && u.protocol === 'https:' && u.hostname.endsWith('.krea.ai') &&
    u.hostname.split('.').every(Boolean) && !u.port && !u.username && !u.password && !text.includes('#') ? 0 : 1;
} catch { process.exitCode = 1; }
"""


def style_address(url):
    if not isinstance(url, str) or subprocess.run(['node', '-e', CHECK_STYLE], input=url, text=True,
            encoding='utf-8', capture_output=True, timeout=15).returncode:
        raise Stop('Invalid style image address. Use the https address printed by upload krea.')
    return url


class Subject:
    def __init__(self, args):
        self.movie = film.Film(args.film)
        self.sheet = args.sheet is not None
        self.kind = 'sheets' if self.sheet else 'plates'
        self.id = args.sheet if self.sheet else args.plate
        self.item = (self.movie.character if self.sheet else self.movie.location)(self.id)
        if not film.IDENT.fullmatch(self.id) or self.item is None:
            raise Stop('Name a character or location id from this film.')
        self.size = (3072, 1024) if self.sheet else (1920, 1080)
        self.runs = contained(self.movie, f'runs/_{self.kind}/{self.id}')

    def take_folder(self, number):
        name = f'runs/_{self.kind}/{self.id}/take{number}'
        folder = contained(self.movie, name)
        for record in ('quote.json', 'approval.json', 'submit_started.json', 'job.json', 'status.json'):
            contained(self.movie, f'{name}/{record}')
        return folder

    def prompt(self):
        path = contained(self.movie, f'prompts/{self.kind}/{self.id}.txt')
        if not path.is_file():
            raise Stop(f'The prompt is missing. Write {path.name} first.')
        with path.open('rb') as handle:
            raw = handle.read(16001)
        if len(raw) > 16000:
            raise Stop('Shorten the prompt to 16,000 bytes or less.')
        body = raw.decode('utf-8-sig')
        if not body.strip():
            raise Stop('The prompt is empty. Write it before continuing.')
        if self.sheet:
            for detail in film.strings(self.item['identifying_details']):
                if detail.strip() and detail not in body:
                    raise Stop(f'Include the identifying detail word for word: {detail}')
        elif not re.search(r'\bno people\b', body, re.I):
            raise Stop('State that there are no people in the plate prompt.')
        return body

    def styles(self, root, upload=False):
        if self.sheet:
            sources = [(p, 0.8) for p in self.item['photos'][:2]]
            if len(sources) != 2 or sources[0] == sources[1]:
                raise Stop('Put the two different picked photos first in photos.')
        else:
            style = self.item.get('plate_style')
            sources = [(style['image'], style['strength'])] if style else []
        cache = contained(self.movie, 'runs/uploads.json')
        known = jobs.uploaded(self.movie)
        result = []
        for name, strength in sources:
            path = contained(self.movie, name)
            digest = jobs.sha256_file(path)
            if digest not in known:
                if not upload:
                    raise Stop(f'{path.name} is not uploaded or changed. Run upload again.')
                reply = jobs.bridge(root, ['upload', ROUTE, str(path), '--sha256', digest])
                if not reply.get('ok'):
                    raise Stop(f"Upload failed ({reply.get('code')}). Check the file before quoting.")
                known[digest] = {'file': name, 'url': style_address(reply['data']['assetUrl']), 'at': jobs.now()}
                jobs.write_json(cache, known)
            result.append({'url': style_address(known[digest]['url']), 'sha256': digest, 'strength': strength})
        return result


def request(subject, styles, body, seed):
    if type(seed) is not int or not 0 <= seed <= 2147483647:
        raise Stop('Use a whole seed from 0 to 2147483647.')
    return {'subject': f'{subject.kind}/{subject.id}', 'model': MODEL, 'route': ROUTE,
            'width': subject.size[0], 'height': subject.size[1], 'styles': styles, 'seed': seed, 'prompt': body}


def options(req):
    opts = ['--width', str(req['width']), '--height', str(req['height'])]
    for style in req['styles']:
        opts += ['--style-image', style['url'], '--strength', str(style['strength'])]
    return opts + ['--seed', str(req['seed']), '--prompt', req['prompt']]


def fingerprint(req):
    return hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()


def image_details(req):
    return f"{req['width']}x{req['height']}, seed {req['seed']}"


def refused(reply, *, submitted=False):
    code = reply.get('code')
    if code == 'KREA_BAD_REQUEST':
        if submitted:
            raise Stop('DSHProxy did not accept the image request. Nothing was sent. Quote again.')
        raise Stop('This DSHProxy cannot generate images or rejected the image command. Nothing was sent. Make the picture by hand as the stage guide describes.')
    raise Stop(f'Not sent ({code}): {reply.get("message")}. Nothing was charged.')


def quote(subject, root, body, styles, seed):
    latest = max((int(p.name[4:]) for p in subject.runs.glob('take*') if p.is_dir() and re.fullmatch(r'take[1-9][0-9]*', p.name)), default=0)
    number = latest if latest and not jobs.closed(subject.take_folder(latest)) else latest + 1
    folder = subject.take_folder(number)
    req = request(subject, styles, body, 1000 + number if seed is None else seed)
    reply = jobs.bridge(root, ['image', 'quote', MODEL, ROUTE, *options(req)])
    if not reply.get('ok'):
        refused(reply)
    data = reply['data']
    (folder/'approval.json').unlink(missing_ok=True)
    record = {'take': number, 'at': datetime.now(timezone.utc).isoformat(), 'request': req,
              'fingerprint': fingerprint(req), 'units': data['compute_units'], 'affordable': data['affordable'],
              'estimated': data['is_estimated'], 'available_units': data['available_compute_units']}
    jobs.write_json(folder/'quote.json', record)
    print(f"{subject.id} take {number}: {image_details(req)}, {record['units']} units ({'estimated' if record['estimated'] else 'quoted'}); "
          f"{record['available_units']} available; affordable: {record['affordable']}. Show the quote and ask before approve.")


@contextmanager
def exclusive(path):
    """Serialize image record changes, including quote replacement versus submit. OS releases on exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop('Another image step is in progress. Wait for its result.') from None
        yield


def run(args):
    subject = Subject(args)
    with exclusive(contained(subject.movie, 'runs/.image-job.lock')):
        execute(args, subject)


def execute(args, subject):
    if args.command == 'collect':
        return collect(subject, jobs.dshproxy_root(args), args.take)
    blocked = film.first_blocked(subject.movie, 'casting' if subject.sheet else 'creative')
    if blocked:
        raise Stop(blocked)
    body = subject.prompt()
    root = jobs.dshproxy_root(args)
    if 'video image quote seedream-5.5 krea' not in (Path(root)/'src/video/command.js').read_text(encoding='utf-8'):
        raise Stop('This DSHProxy cannot generate images. Nothing was sent. Make the picture by hand as the stage guide describes.')
    styles = subject.styles(root, upload=args.command == 'upload')
    if args.command == 'upload':
        print('Style images ready. Ask before sending the prompt for a quote.')
        return
    if args.command == 'quote':
        return quote(subject, root, body, styles, args.seed)
    if args.take < 1:
        raise Stop('Choose a positive take number.')
    folder = subject.take_folder(args.take)
    if jobs.closed(folder):
        raise Stop('This take is closed. Check the job or Krea history; do not send it again.')
    if not (folder/'quote.json').is_file():
        raise Stop('No quote. Run quote first.')
    q = jobs.read_json(folder/'quote.json')
    req = request(subject, styles, body, q['request']['seed'])
    if (fingerprint(req) != q['fingerprint'] or fingerprint(q['request']) != q['fingerprint'] or
            type(q['take']) is not int or q['take'] != args.take):
        raise Stop('The inputs or the quote record changed. Quote again and ask again.')
    if type(q['units']) not in (int, float) or not math.isfinite(q['units']) or q['units'] <= 0 or q['affordable'] is not True:
        raise Stop('The quote has no usable amount, or the balance does not cover it.')
    age = datetime.now(timezone.utc) - datetime.fromisoformat(q['at'])
    if not 0 <= age.total_seconds() <= jobs.QUOTE_MINUTES * 60:
        raise Stop('The quote expired or its time is wrong. Quote again.')
    if args.command == 'approve':
        if not args.by.strip():
            raise Stop('Record who approved, when, and their words.')
        jobs.write_json(folder/'approval.json', {'by': args.by.strip(), 'at': jobs.now(), 'take': args.take,
                        'quote_at': q['at'], 'fingerprint': q['fingerprint'], 'units': q['units']})
        print(f"Approval recorded for {subject.id} take {args.take}, {image_details(req)}, {q['units']} units. Run submit once.")
        return
    submit(folder, root, q, req, args.take)


def submit(folder, root, q, req, number):
    if not (folder/'approval.json').is_file():
        raise Stop('No approval recorded. Show the quote and ask the user.')
    approval = jobs.read_json(folder/'approval.json')
    jobs.check_approval_binding(approval, q, number)
    if (approval.get('fingerprint') != q['fingerprint'] or approval.get('units') != q['units'] or
            not film.words_of(approval.get('by'))):
        raise Stop('The approval does not match the quote. Ask again.')
    cap = jobs.cap_of(q['units'])
    command = ['image', 'submit', MODEL, ROUTE, '--max-units', cap, '--confirm-charge', *options(req)]
    claim = folder/'submit_started.json'
    started = {'at': jobs.now(), 'cap': cap, 'fingerprint': q['fingerprint']}
    with claim.open('x', encoding='utf-8') as handle:
        json.dump(started, handle)
    # The durable claim stays even if the process dies or the answer is unreadable.
    reply = jobs.bridge(root, command, timeout=240)
    if isinstance(reply, dict) and reply.get('ok') is False and reply.get('code') in jobs.NOT_SENT:
        claim.unlink()
        refused(reply, submitted=True)
    data = reply.get('data') if isinstance(reply, dict) and reply.get('ok') is True else None
    if not isinstance(data, dict) or not film.words_of(data.get('id')) or not film.words_of(data.get('status')):
        jobs.write_json(claim, {**started, 'outcome': 'unknown', 'code': reply.get('code') if isinstance(reply, dict) else None})
        raise Stop('OUTCOME UNKNOWN. Do not send again. Ask the user to check their Krea history.')
    jobs.write_json(folder/'job.json', {'at': jobs.now(), 'id': data['id'], 'status': data['status'],
                    'cap': cap, 'fingerprint': q['fingerprint'], 'approved_by': approval['by']})
    print(f"Sent once: job {data['id']}, cap {cap}. Run collect --take {number}.")


def require_https(url):
    if not isinstance(url, str) or urllib.parse.urlsplit(url).scheme != 'https' or not urllib.parse.urlsplit(url).hostname:
        raise Stop('Image address is not https. Nothing downloaded. Do not send the job again.')


class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require_https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


MAX_IMAGE_BYTES = 64 * 1024 * 1024


def verified_size(path):
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise Stop('The image exceeds the byte limit. Check the output and run collect again.')
    with path.open('rb') as handle:
        sig = handle.read(12)
    if not sig:
        raise Stop('The image is empty. Run collect again.')
    if not (sig.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) or sig[:4] == b'RIFF' and sig[8:12] == b'WEBP'):
        raise Stop('No PNG, JPEG or WebP signature. Check the output and run collect again.')
    size = film.image_size(str(path))
    if size is None or min(size) <= 0:
        raise Stop('ffprobe could not measure a positive width and height. Run collect again.')
    return size


def save_image(url, target):
    require_https(url)
    if target.exists():
        print(f'{target.name} already exists. Not overwritten.')
        return verified_size(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        part = Path(tmp.name)
    try:
        with urllib.request.build_opener(SecureRedirect()).open(url, timeout=300) as response, part.open('wb') as out:
            total = 0
            while chunk := response.read(min(1 << 20, MAX_IMAGE_BYTES + 1 - total)):
                total += len(chunk)
                if total > MAX_IMAGE_BYTES:
                    raise Stop('The image exceeds the byte limit. Check the output and run collect again.')
                out.write(chunk)
        size = verified_size(part)
        # Publish only verified bytes; even a concurrent creator wins over this download.
        try:
            os.link(part, target)
        except FileExistsError:
            print(f'{target.name} already exists. Not overwritten.')
            return verified_size(target)
        return size
    except (OSError, HTTPException) as error:
        raise Stop(f'The image could not be saved ({error}). Run collect again.') from None
    finally:
        part.unlink(missing_ok=True)


def collect(subject, root, number):
    folder = subject.take_folder(number)
    if number < 1 or not (folder/'job.json').is_file():
        raise Stop('No sent job for this take. Check its records.')
    ident = jobs.read_json(folder/'job.json')['id']
    if not film.words_of(ident):
        raise Stop('The job id is missing. Check Krea history.')
    reply = jobs.bridge(root, ['status', MODEL, ROUTE, ident])
    if not reply.get('ok') or reply['data'].get('id') != ident:
        raise Stop('Status check failed. Run collect again; do not resend.')
    data = reply['data']
    status = {'id': ident, 'status': data['status'], 'at': jobs.now()}
    jobs.write_json(folder/'status.json', status)
    if status['status'] in ('failed', 'cancelled'):
        raise Stop(f"Job {ident} is {status['status']}. Check Krea history.")
    if status['status'] != 'completed':
        print(f"Job {ident} is {status['status']}. Run collect again later.")
        return
    name = f'{subject.kind}/{subject.id}_take{number}.png'
    target = contained(subject.movie, name)
    size = save_image(data.get('outputUrl'), target)
    print(f'{name}: measured {size[0]}x{size[1]}.')
    if size != subject.size:
        print(f'Wrong size: requested {subject.size[0]}x{subject.size[1]}.')
    jobs.write_json(folder/'status.json', {**status, 'image': name, 'size': size})
    if subject.sheet:
        print('Compare with the casting photos, run film.py pad, then set sheet and sheet_padded. Ask the user at the sheets gate.')
    else:
        print('Check the lighting style, set plate, and ask the user at the plates gate.')


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dshproxy')
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('upload', 'quote', 'approve', 'submit', 'collect'):
        p = sub.add_parser(name)
        p.add_argument('--film', required=True)
        p.add_argument('--dshproxy', default=argparse.SUPPRESS)
        subject = p.add_mutually_exclusive_group(required=True)
        subject.add_argument('--sheet')
        subject.add_argument('--plate')
        if name == 'quote':
            p.add_argument('--seed', type=int)
        if name in ('approve', 'submit', 'collect'):
            p.add_argument('--take', type=int, required=True)
        if name == 'approve':
            p.add_argument('--by', required=True)
    args = parser.parse_args(argv)
    try:
        run(args)
        return 0
    except Stop as error:
        print(f'STOPPED: {error}')
    except (OSError, ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError) as error:
        print(f'STOPPED: Cannot use this file or record ({error}). Check the film and take records.')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
