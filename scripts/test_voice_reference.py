"""Offline voice-reference tests. Media is synthetic; only the transcriber and DSHProxy are stand-ins."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import wave
from unittest.mock import patch

import film
from test_scene_pipeline import Fixture, SCENE, STUB, script


class VoiceTest(Fixture):
    def setUp(self):
        super().setUp()
        self.base = Path(self.root)
        (self.base/'voices').mkdir()
        self.wav = self.media('voices/actor.wav', 3)
        self.voice = {'audio': 'voices/actor.wav', 'from': 'First kitchen take'}
        self.stub = Path(self.proxy)/'src/video/command.js'
        self.stub.write_text('// --reference-audio\n'+STUB.replace("args.map((a) => (a.length > 60 ? a.slice(0, 24) + '...' : a))", 'args'), encoding='utf-8')
        self.transcriber = self.base/'heard.py'
        self.hear('Ready now')
        env = patch.dict(os.environ, SEEDANCE_TRANSCRIBER=str(self.transcriber))
        env.start(); self.addCleanup(env.stop)

    def hear(self, words):
        segments = [{'start': 0, 'end': 2, 'text': words, 'words': [{'t': 0, 'text': words}]}] if words else []
        self.transcriber.write_text('print('+repr(json.dumps({'ok': True, 'engine': 'stub', 'segments': segments}))+')', encoding='utf-8')

    def media(self, name, duration, freq=440):
        path = self.base/name
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'sine=frequency={freq}:duration={duration}','-ar','22050','-ac','2',str(path)], check=True, timeout=30)
        return path

    def cli(self, *args):
        return script('voice_reference.py', *args, '--film', self.film)

    def test_unavailable_transcript_keeps_cut(self):
        self.transcriber.write_text('import sys; sys.exit(1)', encoding='utf-8')
        code, out = self.cut()
        self.assertEqual(code, 0, out)
        self.assertIn('Nobody checked', out); self.assertIn('must listen', out)
        with wave.open(str(self.base/'voices/mara_1.wav')) as wav:
            self.assertEqual(wav.getnframes(), 88200)
        self.assertIn('"voice"', out)

    def test_empty_transcript_deletes_only_new_cut(self):
        previous = self.base/'voices/mara_1.wav'; previous.write_bytes(b'preserve this take')
        self.hear(''); code, out = self.cut()
        self.assertEqual(code, 1, out); self.assertIn('No words', out)
        self.assertTrue(previous.exists()); self.assertEqual(previous.read_bytes(), b'preserve this take')
        self.assertFalse((self.base/'voices/mara_2.wav').exists())

    def test_reference_rules(self):
        short = self.media('short.wav', 1)
        long = self.media('long.wav', 31)
        video = self.base/'video.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=16x16:d=3','-i',str(self.wav),'-shortest',str(video)],check=True,timeout=30)
        video.rename(self.base/'video.wav')
        self.wav.with_suffix('.ogg').write_bytes(self.wav.read_bytes())
        for path, why in [('absent.wav','missing'),('../outside.wav','inside'),('voices/actor.ogg','wav or mp3'),(short.name,'2 to 30'),(long.name,'2 to 30'),('video.wav','video')]:
            with self.subTest(path=path):
                self.raw(lambda m: m['characters'][0].update(voice=dict(self.voice, audio=path)))
                problems = film.problems(film.Film(self.film))['sheets']
                self.assertTrue(any('mara' in p and why in p.lower() for p in problems), problems)
                code, out = self.cli('check'); self.assertEqual(code,1,out); self.assertIn(why,out.lower())


    def cut(self, start='0', end='2', clip='voices/actor.wav', who='mara'):
        return self.cli('cut','--character',who,'--clip',clip,'--from',start,'--to',end)

    def test_cut(self):
        manifest = Path(self.film).read_bytes()
        for n in (1,2):
            code, out = self.cut(); self.assertEqual(code,0,out)
            name = f'voices/mara_{n}.wav'
            for part in (name,'Ready now','Play','sheets','"from"'):
                self.assertIn(part,out)
            with wave.open(str(self.base/name)) as f:
                self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes()),(1,2,44100,88200))
        self.assertEqual(Path(self.film).read_bytes(),manifest)

    def test_cut_refusals(self):
        video = self.base/'mute.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=16x16:d=3',str(video)],check=True,timeout=30)
        manifest = Path(self.film).read_bytes()
        for args, why in [({'end':'1.99'},'2 to 30'),({'end':'31'},'2 to 30'),({'start':'2','end':'4'},'inside the clip'),({'start':'-1'},'inside the clip'),({'clip':video.name},'sound'),({'clip':'../escape.wav'},'inside the film'),({'who':'nobody'},'character id')]:
            with self.subTest(args=args):
                code,out = self.cut(**args); self.assertEqual(code,1,out); self.assertIn(why,out)
        self.hear(''); code,out = self.cut(); self.assertEqual(code,1,out); self.assertIn('No words',out)
        self.hear('Ready now')
        silent = self.base/'silence.wav'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=22050:cl=stereo','-t','3',str(silent)],check=True,timeout=30)
        code,out = self.cut(clip=silent.name); self.assertEqual(code,1,out); self.assertIn('sound',out)
        code,out = self.cut(start='invalid'); self.assertEqual(code,1,out); self.assertNotIn('Traceback',out); self.assertIn('seconds',out)
        self.assertEqual(list((self.base/'voices').glob('mara_*')),[])
        self.assertEqual(Path(self.film).read_bytes(),manifest)

    def test_check_bytes_and_transcript(self):
        import voice_reference as voice
        self.raw(lambda m: m['characters'][0].update(voice=self.voice))
        code, out = self.cli('check','--character','mara'); self.assertEqual(code,0,out)
        for part in ('Ready now','3 s',str(self.wav.stat().st_size)):
            self.assertIn(part, out)
        with patch.object(voice,'MAX_BYTES',100), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(voice.main(['check','--film',self.film]),1)
            self.assertIn('15 MB', output.getvalue()); self.assertIn('15 MB',str(film.problems(film.Film(self.film))['sheets']))

        missing = self.base/'missing.json'
        code,out = script('voice_reference.py','check','--film',str(missing)); self.assertEqual(code,1,out); self.assertIn('Check the film manifest',out)
        self.media('voices/actor.mp3',3)
        self.raw(lambda m: m['characters'][0]['voice'].update(audio='voices/actor.mp3'))
        code,out = self.cli('check'); self.assertEqual(code,0,out); self.assertIn('Ready now',out)
        self.hear(''); code,out = self.cli('check'); self.assertEqual(code,1,out); self.assertIn('No words',out)
        self.assertEqual(film.problems(film.Film(self.film))['sheets'],[])

    def test_legacy_sheets_fingerprint(self):
        # Computed once with git show 6404455:scripts/film.py, on the fixture's sheets.
        self.assertEqual(film.files_fingerprint(film.Film(self.film), 'sheets'),
                         '57b1089a768fbd04878b7745119d30b8764b3c8bc8b6e981eec7ccf338779c4f')

    def test_voice_source_required(self):
        self.raw(lambda m: m['characters'][0].update(voice={'audio': self.voice['audio']}))
        self.assertIn('voice.from', str(film.problems(film.Film(self.film))['sheets']))

    def test_minimum_and_size_limit(self):
        from voice_reference import MAX_BYTES
        self.assertEqual(MAX_BYTES, 15_000_000)
        self.media('voices/actor.wav', 1.9)
        self.raw(lambda m: m['characters'][0].update(voice=self.voice))
        self.assertIn('2 to 30',str(film.problems(film.Film(self.film))['sheets']))
        code, out = self.cli('check'); self.assertEqual(code,1,out); self.assertIn('2 to 30',out)

    def test_voice_fields_and_absolute_path(self):
        for entry, message in [(dict(self.voice, gain=2),'only audio and from'), (dict(self.voice, audio=str(self.wav)),'relative to the film folder')]:
            with self.subTest(message=message):
                self.raw(lambda m: m['characters'][0].update(voice=entry))
                self.assertIn(message,str(film.problems(film.Film(self.film))['sheets']))

    def test_cover_art(self):
        path = self.base/'voices/cover.mp3'
        subprocess.run(['ffmpeg','-v','error','-i',str(self.wav),'-i',str(self.base/'plates/kitchen.png'),'-map','0:a','-map','1:v','-c:v','copy','-disposition:v','attached_pic',str(path)],check=True,timeout=30)
        self.raw(lambda m: m['characters'][0].update(voice=dict(self.voice, audio='voices/cover.mp3')))
        for msg in (str(film.problems(film.Film(self.film))['sheets']),self.cli('check')[1]):
            self.assertIn('cover art',msg); self.assertIn('remove',msg.lower())

    def test_documented_voice_capability(self):
        root = Path(__file__).resolve().parents[1]
        route = (root/'references/route-and-model.md').read_text(encoding='utf-8')
        paragraph = next(p for p in route.split('\n\n') if p.startswith('**Voice references**'))
        self.assertIn('src/video/command.js',paragraph)
        self.assertIn('--reference-audio',paragraph)

    def test_template_omits_voice(self):
        template = Path(__file__).resolve().parents[1]/'templates/film.json'
        self.assertNotIn('voice',json.loads(template.read_bytes())['characters'][0])

    def test_approval_scope(self):
        self.assertEqual(self.status('--require','prompts')[0],0)
        self.raw(lambda m: m['characters'][0].update(voice=self.voice))
        for gate in ('sheets','prompts'):
            self.assertEqual(self.status('--require',gate)[0],1,gate)
        def approve():
            code, out = script('film.py','approve',self.film,'sheets','--by','Owner listened and agreed'); self.assertEqual(code,0,out)
        approve(); self.assertEqual(self.status('--require','prompts')[0],0)
        self.raw(lambda m: m['characters'][0]['voice'].update({'from':'Second take'}))
        self.assertEqual(self.status('--require','sheets')[0],1); approve()
        self.media('voices/actor.wav',3,550); self.assertEqual(self.status('--require','sheets')[0],1)


    def scene(self, count=1, seconds=3, tokens=None):
        actors = self.manifest['characters']; scene = self.manifest['scenes'][0]
        # Put the cast and the scene in opposite orders.
        ids = ['mara','guest','cook','host'][:count]
        for i, ident in enumerate(ids):
            actor = actors[0] if not i else dict(actors[0],id=ident)
            if i: actors.append(actor)
            name = f'voices/{ident}.wav'; self.media(name,seconds,400+i*100)
            actor['voice'] = dict(self.voice,audio=name)
        ids.reverse()
        scene['references'] = ['character:'+i for i in ids]+['location:kitchen'] if ids else scene['references']
        prompt = SCENE
        if len(ids)>1:
            prompt = prompt.replace('@Image2',f'@Image{len(ids)+1}')
            row = next(s for s in prompt.splitlines() if s.startswith('@Image1 —'))
            prompt = prompt.replace(row,'\n'.join(row.replace('@Image1',f'@Image{n}') for n in range(1,len(ids)+1)))
        if tokens is None: tokens = ' '.join(f'@Audio{n} is the voice of {who}.' for n,who in enumerate(ids,1))
        prompt = prompt.replace('Quiet kitchen,',tokens+' Quiet kitchen,')
        self.write(scene['prompt'],prompt); self.save()
        return prompt[prompt.index('SCENE CONTEXT'):].strip()

    def ok(self,*args):
        code,out = self.job(*args); self.assertEqual(code,0,out)

    def test_audio_linter(self):
        import lint_prompt
        self.assertEqual(lint_prompt.check_scene(SCENE),[])
        for tags in ('@Audio1','@Audio1 @Audio2 @Audio3'):
            self.assertEqual(lint_prompt.check_scene(SCENE.replace('Quiet kitchen',tags+' Quiet kitchen')),[])
        for tag in ('@Audio2','@Audio4','@Audio0','@audio1','@Audio01','@Audio1x','@ Audio1','@Video1'):
            with self.subTest(tag=tag):
                problems = lint_prompt.check_scene(SCENE.replace('Quiet kitchen',tag+' Quiet kitchen'))
                self.assertIn('ERROR',[x[0] for x in problems])
                if tag not in ('@Audio2','@Video1'):
                    self.assertIn('Use only @Audio1, @Audio2 or @Audio3',str(problems))

    def test_audio_tag_scope(self):
        import lint_prompt
        for phrase in ('@audiovisual brand','@Audiox'):
            self.assertEqual(lint_prompt.check_scene(SCENE.replace('Quiet kitchen',phrase+' Quiet kitchen')),[])
        for tag in ('@ Audio 1','@AUDIO1'):
            self.assertIn('Use only @Audio1',str(lint_prompt.check_scene(SCENE.replace('Quiet kitchen',tag+' Quiet kitchen'))))
        self.assertIn(('ERROR','reference-kind','only reference images can be sent; remove video and audio references'),lint_prompt.check_scene(SCENE.replace('Quiet kitchen','@Video1 Quiet kitchen')))

    def test_thirty_seconds_in_total(self):
        self.scene(2,15); self.ok('upload'); self.ok('quote'); self.assertEqual(len(self.calls('quote')),1)

    def test_voice_disclosure(self):
        self.scene(2); self.media('voices/guest.wav',2.5,770); self.save(); self.ok('upload')
        for args in [('quote',),('approve','--take','1','--by','owner agreed')]:
            code, out = self.job(*args); self.assertEqual(code,0,out)
            self.assertIn('voices/guest.wav (2.5 s)',out); self.assertIn('voices/mara.wav (3 s)',out)
            self.assertLess(out.index('voices/guest.wav'),out.index('voices/mara.wav'))

    def test_audio_commands(self):
        body = self.scene(2); self.ok('upload'); self.ok('upload')
        paths = [self.base/p for p in ('sheets/mara_2.4x1.png','plates/kitchen.png','voices/guest.wav','voices/mara.wav')]
        self.assertEqual(self.calls('upload'),[['upload','krea',str(p)]+(['--sha256',hashlib.sha256(p.read_bytes()).hexdigest()] if p.suffix=='.wav' else []) for p in paths])
        self.ok('quote','--draft'); self.ok('approve','--take','1','--by','owner agreed'); self.ok('submit','--take','1')
        url = 'https://app-uploads.krea.ai/test/'
        opts = ['--duration','8','--reference',url+'mara_2.4x1.png','--reference',url+'mara_2.4x1.png','--reference',url+'kitchen.png','--reference-audio',url+'guest.wav','--reference-audio',url+'mara.wav','--draft']
        self.assertEqual(self.calls('quote'),[['quote','seedance-2.5','krea','--prompt',body,*opts]])
        self.assertEqual(self.calls('submit'),[['submit','seedance-2.5','krea','--max-units','760.67','--confirm-charge',*opts,body]])

    def refused(self,command,why):
        code,out = self.job(command); self.assertEqual(code,1,out); self.assertIn(why,out)

    def test_four_voices(self):
        self.scene(4)
        for cmd in ('upload','quote'): self.refused(cmd,'mara'); self.refused(cmd,'three')
        self.assertEqual(self.calls(),[])

    def test_total_duration(self):
        self.scene(2,16)
        for cmd in ('upload','quote'): self.refused(cmd,'30 seconds')
        self.assertEqual(self.calls(),[])

    def test_missing_audio_token(self):
        self.scene(2,tokens=''); self.ok('upload'); self.refused('quote','@Audio1'); self.refused('quote','whose voice'); self.assertEqual(self.calls('quote'),[])
        self.write('prompts/01_mara.txt',(self.base/'prompts/01_mara.txt').read_text(encoding='utf-8').replace('Quiet kitchen','@Audio1 Quiet kitchen')); self.save(); self.refused('quote','@Audio2')

    def test_unbound_audio_token(self):
        self.scene(0,tokens='@Audio1'); self.ok('upload'); self.refused('quote','@Audio1'); self.assertEqual(self.calls('quote'),[])

    def test_old_proxy(self):
        self.scene(); self.stub.write_text(STUB,encoding='utf-8')
        for cmd in ('upload','quote'): self.refused(cmd,'cannot send a voice reference')
        self.assertEqual(self.calls(),[])

    def test_downgrade_after_approval(self):
        self.scene(); self.ok('upload'); self.ok('quote'); self.ok('approve','--take','1','--by','yes')
        self.stub.write_text(STUB,encoding='utf-8'); code,out = self.job('submit','--take','1'); self.assertEqual(code,1,out); self.assertIn('cannot send a voice reference',out)
        self.assertEqual(self.calls('submit'),[]); self.assertFalse(Path(self.take(1,'submit_started.json')).exists())

    def test_duplicate_address(self):
        self.scene(2); actor, other = self.manifest['characters']; other['voice'] = actor['voice']; self.save(); self.ok('upload'); self.refused('quote','only once'); self.assertEqual(self.calls('quote'),[])

    def test_without_voice(self):
        self.stub.write_text(STUB,encoding='utf-8'); self.ok('upload'); self.ok('quote'); self.ok('approve','--take','1','--by','yes'); self.ok('submit','--take','1')
        self.assertEqual([c[0] for c in self.calls()],['upload','upload','quote','submit'])
        self.assertFalse(any('--reference-audio' in c for c in self.calls()))
        # The pre-voice quote used this four-part payload with two-element image records.
        urls = ['https://app-uploads.krea.ai/test/mara_2.4x1.png','https://app-uploads.krea.ai/test/kitchen.png']
        hashes = [hashlib.sha256((self.base/p).read_bytes()).hexdigest() for p in ('sheets/mara_2.4x1.png','plates/kitchen.png')]
        payload = [SCENE[SCENE.index('SCENE CONTEXT'):].strip(),list(zip(urls,hashes)),{'resolution':'720p'},8]
        quote=json.loads(Path(self.take(1,'quote.json')).read_text()); self.assertEqual(quote['references'],urls)
        self.assertEqual(quote['fingerprint'],hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest())

    def test_cached_addresses(self):
        self.scene(); self.ok('upload')
        cache = self.base/'runs/uploads.json'; original = json.loads(cache.read_text())
        for name, bad in [('voices/mara.wav', 'http://evil.invalid/x.txt'),
                          ('voices/mara.wav', 'https://app-uploads.krea.ai/test/x.txt'),
                          ('voices/mara.wav', 'https://app-uploads.krea.ai/test/x.wav?q=1'),
                          ('voices/mara.wav', 'https://app-uploads.krea.ai/test/x.txt?q=.mp3'),
                          ('sheets/mara_2.4x1.png', 'http://app-uploads.krea.ai/test/a.png'),
                          ('sheets/mara_2.4x1.png', 'https://user@app-uploads.krea.ai/a.png'),
                          ('sheets/mara_2.4x1.png', 'https://app-uploads.krea.ai:444/a.png'),
                          ('sheets/mara_2.4x1.png', 'https://app-uploads.krea.ai/a.png#part'),
                          ('sheets/mara_2.4x1.png', 'https://notkrea.ai/a.png')]:
            with self.subTest(bad=bad):
                entries = json.loads(json.dumps(original)); digest = hashlib.sha256((self.base/name).read_bytes()).hexdigest()
                entries[digest]['url'] = bad; self.write(cache,json.dumps(entries))
                self.refused('quote','upload again'); self.assertEqual(self.calls('quote'),[])
        self.ok('upload'); self.ok('quote'); self.assertEqual(len(self.calls('quote')),1)

    def test_quote_binding(self):
        self.scene(); self.ok('upload'); self.ok('quote')
        self.media('voices/mara.wav',3,720); self.save(); self.ok('upload')
        self.assertEqual(len(self.calls('upload')),4)
        code,out=self.job('approve','--take','1','--by','yes'); self.assertEqual(code,1,out); self.assertIn('changed',out)
        self.ok('quote'); cache = self.base/'runs/uploads.json'; known=json.loads(cache.read_text())
        digest=hashlib.sha256((self.base/'voices/mara.wav').read_bytes()).hexdigest(); known[digest]['url'] = known[digest]['url'].replace('/test/', '/new/'); self.write(cache,json.dumps(known))
        self.assertEqual(self.job('approve','--take','1','--by','yes')[0],1)
        self.ok('quote'); del self.manifest['characters'][0]['voice']; self.save()
        self.assertEqual(self.job('approve','--take','1','--by','yes')[0],1)

    def test_finish(self):
        self.manifest['keeper'].update(mode='finish-draft',resolution='4k'); self.scene(); self.ok('upload'); self.ok('quote','--draft'); self.ok('approve','--take','1','--by','yes'); self.ok('submit','--take','1'); self.ok('collect','--take','1','--no-download')
        self.write(self.take(1,'review.md'),'Answer: checked\n'*10+'Verdict: use whole')
        self.ok('quote','--from-take','1'); self.ok('approve','--take','2','--by','yes'); self.ok('submit','--take','2'); opts=['--finish','job-1','--resolution','4k','--duration','8']
        self.assertEqual(self.calls('quote')[-1],['quote','seedance-2.5','krea',*opts]); self.assertEqual(self.calls('submit')[-1],['submit','seedance-2.5','krea','--max-units','4212.00','--confirm-charge',*opts])


if __name__ == '__main__':
    unittest.main()
