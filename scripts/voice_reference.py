"""Check a character's recorded voice, or cut it from a clip of the film."""
import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import subprocess
import sys

import review_clip

MAX_BYTES = 15_000_000


class Invalid(ValueError):
    """An explanation the user can act on."""


def contained(movie, name):
    path = movie.file(name)
    if not path or not Path(path).resolve().is_relative_to(Path(movie.root).resolve()):
        raise Invalid('Choose a path inside the film folder.')
    return Path(path)


def probe(path):
    if not path.is_file():
        raise Invalid('The file is missing. Choose an existing file in the film folder.')
    try:
        raw = subprocess.run(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type','-of','json',str(path)],
                             capture_output=True, check=True, timeout=60)
        facts = json.loads(raw.stdout)
        seconds = Decimal(facts['format']['duration'])
        if not seconds.is_finite():
            raise ValueError
        return seconds, {s['codec_type'] for s in facts['streams']}
    except (OSError, ValueError, KeyError, InvalidOperation, subprocess.SubprocessError):
        raise Invalid('The file could not be measured. Check ffprobe and choose readable media.') from None


def inspect_voice(movie, character):
    voice = character['voice']
    if not isinstance(voice, dict) or not isinstance(voice.get('from'), str) or not voice['from'].strip():
        raise Invalid('Set voice.audio to the recording and describe its source in voice.from.')
    path = contained(movie, voice.get('audio'))
    if path.suffix.lower() not in ('.wav', '.mp3'):
        raise Invalid('Use wav or mp3 for the voice reference.')
    duration, streams = probe(path)
    if 'audio' not in streams or 'video' in streams:
        raise Invalid('Choose a recording with an audio stream and no video stream.')
    if not 2 <= duration <= 30:
        raise Invalid('Choose a recording from 2 to 30 seconds long.')
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise Invalid('Choose a recording of at most 15 MB.')
    return path, duration, size


def words(path):
    heard = review_clip.transcript(str(path), False, True)
    if not heard['ok']:
        raise Invalid(f"The transcript is unavailable ({heard['reason']}). Check the local transcriber and try again.")
    text = ' '.join(s['text'] for s in heard['segments'])
    if not review_clip.spoken_tokens(text):
        raise Invalid('No words were heard. Choose a stretch with clear speech.')
    return text


def cut_voice(movie, args):
    try:
        start, end = Decimal(args.start), Decimal(args.end)
    except InvalidOperation:
        raise Invalid('Give the start and end as numbers in seconds.') from None
    if not start.is_finite() or not end.is_finite() or not 2 <= end-start <= 30:
        raise Invalid('Choose a stretch from 2 to 30 seconds long.')
    clip = contained(movie, args.clip)
    duration, streams = probe(clip)
    if start < 0 or end > duration:
        raise Invalid('Choose a stretch entirely inside the clip.')
    if 'audio' not in streams:
        raise Invalid('Choose a clip with sound.')
    import wave
    folder = contained(movie, 'voices'); folder.mkdir(exist_ok=True)
    # Capture bounded PCM before publishing the WAV. The exclusive open reserves its number.
    raw = subprocess.run(['ffmpeg','-v','error','-ss',str(start),'-i',str(clip),'-t',str(end-start),
                          '-map','0:a:0','-ac','1','-ar','44100','-c:a','pcm_s16le','-f','s16le','-'],
                         check=True, capture_output=True, timeout=120).stdout
    if len(raw) < 2*44100*2 or not any(raw):
        raise Invalid('Choose a stretch with at least two seconds of audio and audible sound.')
    number = 1
    while True:
        target = folder/f'{args.character}_{number}.wav'
        try:
            handle = target.open('xb'); break
        except FileExistsError:
            number += 1
    try:
        with handle, wave.open(handle,'wb') as wav:
            wav.setparams((1,2,44100,0,'NONE','not compressed')); wav.writeframes(raw)
        text = words(target)
    except BaseException:
        target.unlink(); raise
    voice = {'audio': 'voices/'+target.name, 'from': f'{args.clip}, {start} to {end} seconds'}
    print(f'Heard: {text}. Play {voice["audio"]} to the user and ask whether this is the character\'s voice.')
    print('If they agree, add this field to the character, then ask for sheets approval again:')
    print(json.dumps({'voice':voice}, ensure_ascii=False)[1:-1])


def main(argv):
    import film
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    check = sub.add_parser('check'); check.add_argument('--film', required=True); check.add_argument('--character')
    cut = sub.add_parser('cut'); cut.add_argument('--film', required=True); cut.add_argument('--character', required=True)
    cut.add_argument('--clip',required=True); cut.add_argument('--from', dest='start', required=True)
    cut.add_argument('--to', dest='end', required=True)
    args = parser.parse_args(argv)
    try:
        movie = film.Film(args.film)
        characters = film.objects(movie.data, 'characters')
        if args.character is not None:
            character = movie.character(args.character)
            if character is None or not film.IDENT.fullmatch(args.character):
                raise Invalid('Choose a character id from the film.')
            characters = [character]
        if args.command == 'cut':
            cut_voice(movie, args); return 0
        failures = False
        for character in characters:
            if 'voice' in character:
                try:
                    path, duration, size = inspect_voice(movie, character)
                    print(f"{character['id']}: {duration.normalize():f} s, {size} bytes. Heard: {words(path)}. Play it to the user.")
                except Invalid as error:
                    print(f"{character.get('id', '?')}: {error}"); failures = True
        if not any('voice' in c for c in characters):
            print('No voice reference is set. Continue without one or cut a recording from a speaking take.')
        return int(failures)
    except Invalid as error:
        print(error)
    except (OSError, ValueError, subprocess.SubprocessError, ArithmeticError) as error:
        print(f'Could not read the film or process the recording ({type(error).__name__}). Check the film manifest, media paths, cut times and local ffmpeg installation.')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
