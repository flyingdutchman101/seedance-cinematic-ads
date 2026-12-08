"""Exercise the local edit commands on generated media only."""
import array
import copy
import hashlib
import json
import re
from unittest import mock
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('assemble.py').resolve()


def ff(*args):
    return subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', *args], check=True, capture_output=True).stdout


class EditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.assets = Path(tmp.name)
        ff('-f', 'lavfi', '-i', 'color=black:s=320x180:r=25:d=3', '-f', 'lavfi', '-i', 'sine=f=512:d=3', cls.assets/'one.mp4')
        ff('-f', 'lavfi', '-i', 'color=blue:s=100x100:r=25:d=2', cls.assets/'two.mp4')
        for name, color, size in [('card', 'green', '320x180'), ('tile', 'white', '40x40')]:
            ff('-f', 'lavfi', '-i', f'color={color}:s={size}', '-frames:v', '1', cls.assets/(name+'.png'))
        ff('-f', 'lavfi', '-i', 'sine=f=256:d=0.4', cls.assets/'tone.wav')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'film'
        shutil.copytree(self.assets, self.root)
        (self.root/'film.json').write_text('{"scenes":[{"id":"sources","seconds":4}]}')
        for n,name in enumerate(('one.mp4','two.mp4','change.mp4'),1): self.take('sources',n,name,'keep')
        self.edit = {'width':320, 'height':180, 'fps':25, 'video':[
            {'clip':'one.mp4', 'in':0.4, 'out':1.4}, {'clip':'two.mp4', 'in':0, 'out':0.8},
            {'card':'card.png', 'seconds':0.4}], 'audio':{'clips':1}, 'output':'post/edit.mp4'}

    def command(self, cmd='check', *args, good=True, env=None):
        path = self.root/'edit.json'
        path.write_text(json.dumps(self.edit), encoding='utf8')
        result = subprocess.run([sys.executable, SCRIPT, cmd, self.root/'film.json' if cmd=='propose' else path, *args],
                                capture_output=True, text=True, env=env,
                                encoding=(env or {}).get('PYTHONIOENCODING'))
        text = result.stdout + result.stderr
        self.assertNotIn('Traceback', text)
        self.assertEqual(result.returncode == 0, good, text)
        return text

    def test_bad_entries(self):
        self.edit.update(overlays=[{'image':'tile.png','x':0,'y':0,'start':0,'end':1}],
                         captions=[{'text':'Check it.', 'start':0.2,'end':0.8}])
        self.edit['audio'].update(music=[{'file':'tone.wav','gain':0.5,'loud':[{'from':1,'to':2,'gain':1}]}],
                                  extra=[{'file':'tone.wav','gain':1,'at':0.5}])
        base = self.edit
        (self.root/'bad.mp4').write_bytes(b'not a clip')
        shutil.copyfile(self.assets/'one.mp4',self.root.parent/'outside.mp4')
        cases = {'video.0.clip':['missing.mp4','bad.mp4','../outside.mp4'], 'video.0.in':[-1,1.4,1.3,True],
                 'video.0.out':[3.1], 'video.2.seconds':[0.15], 'video.2.card':['one.mp4'],
                 'overlays.0.start':[-0.1,1.1],'overlays.0.end':[2.3],'overlays.0.x':[-1,281],
                 'overlays.0.y':[-1,141], 'overlays.0.fade_in':[-0.2,1.1], 'overlays.0.fade_out':[1.1],
                 'captions.0.text':['  ','line\nbreak'], 'captions.0.start':[-1,1], 'captions.0.end':[2.3],
                 'audio.music.0.loud.0.from':[-0.1,2.1], 'audio.music.0.loud.0.to':[2.3],
                 'audio.extra.0.at':[-0.1,2.1], 'audio.extra.0.file':['card.png'], 'audio.music.0.gain':['1'],
                 'output':['edit.mp4','post/edit.mov','post/../edit.mp4'], 'width':['320'], 'fps':[False],
                 'video':[{}], 'audio.music':[None], 'extra_field':[0]}
        for prefix in ['video.0','video.2','overlays.0','captions.0','audio','audio.music.0','audio.music.0.loud.0','audio.extra.0']:
            cases[prefix+'.unknown'] = [0]
        for key, values in cases.items():
            for value in values:
                with self.subTest(key=key,value=value):
                    self.edit = copy.deepcopy(base)
                    parts = key.split('.')
                    obj = self.edit
                    for p in parts[:-1]: obj = obj[int(p) if p.isdigit() else p]
                    obj[parts[-1]] = value
                    text = self.command(good=False)
                    self.assertIn(parts[0],text)

    def take(self, scene, n, clip, verdict, words=None, status='completed'):
        folder = self.root/'runs'/scene/f'take{n}'
        folder.mkdir(parents=True)
        (folder/'status.json').write_text(json.dumps({'status':status,'clip':clip}))
        (folder/'review.md').write_text('Answer: checked\n'*10+'Verdict: '+verdict+'\n')
        if words is not None:
            (folder/'measures.json').write_text(json.dumps({'transcript':{'ok':True,'segments':[
                {'end':max(words,default=0),'words':[{'text':'Wait','t':t} for t in words]}]}}))

    def test_propose(self):
        (self.root/'film.json').write_text(json.dumps({'scenes':[{'id':s,'seconds':4} for s in ('first','empty','last','edge')]}))
        self.take('first',2,'two.mp4','keep')
        self.take('first',10,'one.mp4','keep',[0.8,1.3,1.6])
        self.take('first',11,'two.mp4','ReDo this')
        self.take('first',12,'two.mp4','Rejected sound')
        self.take('first',13,'two.mp4','')
        self.take('first',14,'two.mp4','keep',status='pending')
        self.take('last',1,'two.mp4','keep',[])
        self.take('edge',1,'one.mp4','keep',[0.1,2.9])
        text = self.command('propose')
        for s in ('first','take10','empty: missing','last','whole clip','words'): self.assertIn(s,text)
        proposal = json.loads((self.root/'edit.proposed.json').read_text())
        self.assertEqual(proposal['video'],[{'clip':'one.mp4','in':0.5,'out':2}, {'clip':'two.mp4','in':0,'out':2},
                                            {'clip':'one.mp4','in':0,'out':3}])
        self.assertEqual(json.loads((self.root/'edit.json').read_text()), self.edit)

    def render(self, name='cut', draft=False):
        self.edit['output'] = f'post/{name}.mp4'
        self.command('render', *(['--draft'] if draft else []))
        return self.root/'post'/(name+('_draft' if draft else '')+'.mp4')

    def test_draft_and_no_overwrite(self):
        path = self.render(draft=True)
        facts = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_format','-show_streams','-of','json',path]))
        v,a = facts['streams']
        self.assertEqual((v['width'],v['height'],v['codec_name'],v['r_frame_rate'],a['codec_name']), (160,90,'h264','25/1','aac'))
        self.assertAlmostEqual(float(facts['format']['duration']),2.2,delta=1/25)
        report = json.loads(path.with_suffix('.measures.json').read_text())
        self.assertEqual((report['width'],report['height'],report['fps'],report['has_sound']), (160,90,25,True))
        self.assertAlmostEqual(report['seconds'],2.2,delta=1/25)
        self.assertEqual([r['source'] for r in report['timeline']],['one.mp4','two.mp4','card.png'])
        self.assertIsInstance(report['true_peak_db'],float)
        before = path.read_bytes()
        self.assertIn('new name',self.command('render','--draft',good=False))
        self.assertEqual(before,path.read_bytes())
        path.unlink()
        self.assertIn('new name',self.command('render','--draft',good=False))
        self.assertFalse(path.exists())

    def test_rejected_take(self):
        for verdict in ('rEjeCt sound','REDO this'):
            with self.subTest(verdict=verdict):
                (self.root/'runs/sources/take1/review.md').write_text('Answer: yes\n'*10+'Verdict: '+verdict)
                self.assertIn('one.mp4',self.command('render',good=False))
                self.edit['output'] = f'post/{verdict[:3]}.mp4'
                text = self.command('render','--draft')
                self.assertRegex(text,r'Warning[^\n]*one\.mp4')

    def test_manifest_required(self):
        (self.root/'film.json').unlink()
        text = self.command('render',good=False)
        self.assertIn('--draft',text)
        self.assertIn('film folder',text)
        self.assertIn('not checked',self.command('render','--draft'))

    def test_review_hash(self):
        folder = self.root/'runs/sources/take1'
        clip = self.root/'one.mp4'
        result = subprocess.run([sys.executable,SCRIPT.with_name('review_clip.py'),clip,'--out',folder,'--no-transcript'],capture_output=True)
        self.assertEqual(result.returncode,0,result.stderr)
        data = json.loads((folder/'measures.json').read_text())
        self.assertEqual(data.get('sha256'),hashlib.sha256(clip.read_bytes()).hexdigest())
        (folder/'review.md').write_text('Answer: checked\n'*10+'Verdict: keep')
        self.edit['video'] = [self.edit['video'][0]]
        self.assertNotIn('could not be checked',self.command('render'))
        shutil.copyfile(self.root/'two.mp4',clip)
        self.edit['output'] = 'post/check.mp4'
        text = self.command('render',good=False)
        self.assertIn('take1',text)
        self.assertIn('one.mp4',text)
        del data['sha256']
        (folder/'measures.json').write_text(json.dumps(data))
        self.assertRegex(self.command('render'),r'take1[^\n]*could not be checked')

    def test_word_tail(self):
        folder = self.root/'runs/sources/take1'
        (folder/'measures.json').write_text(json.dumps({'transcript':{'ok':True,'segments':[
            {'words':[{'text':'Wait','t':0.7}], 'end':1.2}]}}))
        (self.root/'runs/sources/take2/status.json').write_text('{"status":"pending"}')
        self.command('propose')
        row, = json.loads((self.root/'edit.proposed.json').read_text())['video']
        self.assertAlmostEqual(row['out'],1.6)

    def test_review_gate(self):
        (self.root/'film.json').write_text('{"scenes":[{"id":"first","seconds":4}]}')
        self.take('first',1,'one.mp4','keep')
        text = self.command('render',good=False)
        self.assertIn('two.mp4',text)
        self.assertIn('reviewed',text)
        text = self.command('render','--draft')
        self.assertIn('Warning',text)
        self.assertIn('two.mp4',text)
        self.assertTrue((self.root/'post/edit_draft.mp4').is_file())
        self.take('first',2,'two.mp4','keep')
        self.command('render')

    @staticmethod
    def pixels(path,t,crop):
        return ff('-ss',str(t),'-i',path,'-frames:v','1','-vf','crop='+crop+',format=gray','-f','rawvideo','-')

    def test_overlay_fades_and_window(self):
        plain = self.render('plain')
        self.edit['overlays'] = [{'image':'tile.png','start':0.16,'end':0.88,'x':60,'y':20,'fade_in':0.2,'fade_out':0.2}]
        marked = self.render('marked')
        def delta(at):
            crop = '20:20:68:28'
            return sum(abs(a-b) for a,b in zip(self.pixels(marked,at,crop),self.pixels(plain,at,crop)))/400
        self.assertGreater(delta(0.48),200)
        for at in (0.24,0.8): self.assertTrue(30<delta(at)<180,at)
        for at in (0,0.92): self.assertLess(delta(at),3)
        # With no fades, a too-long window cannot be hidden behind transparent pixels.
        self.edit['overlays'][0].update(fade_in=0,fade_out=0)
        marked = self.render('steady')
        for at in (0.06,0.98): self.assertLess(delta(at),3)
        for at in (0.28,0.76): self.assertGreater(delta(at),200)

    def test_captions(self):
        # Discover a font independently of the assembler, including user-installed fonts.
        base = Path(Path.home().anchor)
        folders = [Path(os.environ.get('WINDIR',''))/'Fonts', base/'usr/share/fonts',base/'System/Library/Fonts',
                   Path.home()/'.local/share/fonts',Path.home()/'Library/Fonts']
        override = Path(os.environ.get('SEEDANCE_FONT',''))
        preferred = [override,folders[0]/'arial.ttf',folders[1]/'truetype/dejavu/DejaVuSans.ttf',folders[2]/'Supplemental/Arial.ttf']
        font = next((p for p in preferred if p.is_file()),None) or next((p for folder in folders for p in folder.rglob('*.ttf')),None)
        if font is None: self.skipTest('No system font available for caption comparison.')
        self.edit['captions'] = [{'text':"It's 50%: [ready]",'start':0.2,'end':0.8}]
        self.assertIn('SEEDANCE_FONT',self.command('render',good=False,env=dict(os.environ,SEEDANCE_FONT=str(self.root/'missing.ttf'))))
        self.command('render',env=dict(os.environ,SEEDANCE_FONT=str(font)))
        with_font = self.root/'post/edit.mp4'
        # The 180-pixel canvas calls for 10-pixel type. Compare ink width to the same font at that size.
        shutil.copyfile(font,self.root/'reference.ttf')
        (self.root/'caption.txt').write_text(self.edit['captions'][0]['text'],encoding='utf8')
        ref = subprocess.check_output(['ffmpeg','-v','error','-f','lavfi','-i','color=black:s=320x180',
                  '-vf','drawtext=fontfile=reference.ttf:textfile=caption.txt:expansion=none:fontsize=10:fontcolor=white:x=0:y=50,format=gray',
                  '-frames:v','1','-f','rawvideo','-'],cwd=self.root)
        def ink_width(frame):
            xs = [i%320 for i,pixel in enumerate(frame) if pixel>80]
            return max(xs)-min(xs)+1
        self.assertAlmostEqual(ink_width(self.pixels(with_font,0.52,'320:180:0:0')),ink_width(ref),delta=2)
        del self.edit['captions']
        plain = self.render('plain')
        for at,expected in [(0,False),(0.52,True),(0.92,False)]:
            frames = [self.pixels(p,at,'200:80:60:96') for p in (with_font,plain)]
            changed = sum(abs(a-b)>80 for a,b in zip(*frames))
            self.assertEqual(changed>50,expected,(at,changed))

    @staticmethod
    def rms(path,at,duration=0.1):
        raw = ff('-i',path,'-ss',str(at),'-t',str(duration),'-vn','-ar','48000','-ac','1','-f','f32le','-')
        samples = array.array('f',raw)
        return math.sqrt(sum(x*x for x in samples)/len(samples))

    def test_clip_gain_and_pickup(self):
        self.edit['video'] = [dict(clip='one.mp4', **{'in':0,'out':1}, gain=g) for g in (1, .25, 0)]
        ff('-f','lavfi','-i','sine=f=800:d=0.15','-af','adelay=350,apad=whole_dur=1',self.root/'pickup.wav')
        self.edit['audio']['music'] = [dict(file='pickup.wav',gain=1,source_in=.25,at=2.2)]
        path = self.render('alignment')
        self.assertAlmostEqual(self.rms(path,1.3)/self.rms(path,.3), .25, delta=.025, msg='decoded clip gain ratio must be one quarter')
        self.assertLess(self.rms(path,2.1,.08), .0005)
        self.assertLess(self.rms(path,2.21,.06), .0005)
        self.assertGreater(self.rms(path,2.32,.08), .01,'the retained pickup must land at the story turn')

    def test_mix_and_loudness(self):
        self.edit['video'] = [{'clip':'one.mp4','in':0,'out':3}]
        outputs = []
        for target in (-14,-22):
            self.edit['audio']['loudness'] = target
            path = self.render(str(target))
            # Measure the encoded stream, independently of the sidecar, with the EBU meter.
            import re
            log = subprocess.run(['ffmpeg','-i',path,'-vn','-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr
            measured = float(re.findall(r'I:\s+(-?[\d.]+) LUFS',log)[-1])
            self.assertAlmostEqual(measured,target,delta=0.5)
            peak = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS',log)[-1])
            self.assertLessEqual(peak,-1.4)
            measures = json.loads(path.with_suffix('.measures.json').read_text())
            self.assertAlmostEqual(measures['integrated_lufs'],measured,delta=0.3)
            self.assertAlmostEqual(measures['true_peak_db'],peak,delta=0.2)
            outputs.append(self.rms(path,1))
        self.assertGreater(outputs[0],outputs[1]*2)
        self.edit['audio'] = {'clips':0}
        silent = self.render('silent')
        self.assertLess(self.rms(silent,1),0.0001)
        self.edit['audio']['music'] = [{'file':'tone.wav','gain':0.15,'loud':[{'from':1,'to':2,'gain':0.75}]}]
        music = self.render('music')
        self.assertGreater(self.rms(music,2.6),0.01)
        self.assertGreater(self.rms(music,1.4),3*self.rms(music,0.4))
        self.edit['audio'].update(music=[],extra=[{'file':'tone.wav','at':1.2,'gain':1}])
        extra = self.render('extra')
        self.assertLess(self.rms(extra,1),0.0001)
        self.assertGreater(self.rms(extra,1.3),0.01)
        self.assertLess(self.rms(extra,1.8),0.0001)

    def test_absent_transcript_and_bad_measures(self):
        (self.root/'film.json').write_text('{"scenes":[{"id":"first","seconds":4}]}')
        self.take('first',1,'one.mp4','keep')
        self.assertIn('whole clip',self.command('propose'))
        measures = self.root/'runs/first/take1/measures.json'
        measures.write_text('{"transcript": null}')
        self.assertIn('whole clip',self.command('propose'))
        measures.write_text('[]')
        self.assertIn('measures.json',self.command('propose',good=False))

    def test_trim_pad_card_and_join(self):
        ff('-f','lavfi','-i','color=white:s=320x180:r=25:d=0.4','-f','lavfi','-i','color=red:s=320x180:r=25:d=0.8',
           '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]',self.root/'change.mp4')
        self.edit['video'][0] = {'clip':'change.mp4','in':0.4,'out':1.2}
        p = self.render('picture')
        def rgb(t,x):
            raw = ff('-ss',str(t),'-i',p,'-vf',f'crop=4:4:{x}:88,format=rgb24','-frames:v','1','-f','rawvideo','-')
            return tuple(raw[:3])
        r,g,b = rgb(0.08,156); self.assertTrue(r>200 and max(g,b)<30,(r,g,b))
        self.assertLess(max(rgb(0.92,4)),10)  # black padding beside a square blue source
        r,g,b = rgb(0.92,156); self.assertTrue(b>200 and max(r,g)<30,(r,g,b))
        r,g,b = rgb(1.84,156); self.assertTrue(g>90 and max(r,b)<30,(r,g,b))
        self.edit['video'] = [{'clip':'one.mp4','in':0.4,'out':1.4}]*2
        p = self.render('join')
        for at in (0.996,1.0): self.assertLess(self.rms(p,at,0.004),0.3*self.rms(p,0.5))

    def test_caption_limits_and_console(self):
        cap = {'text':'x'*52,'start':0,'end':1}
        self.edit['captions'] = [cap]
        self.command()
        for text,reason in [('x'*53,'52 characters'),('Wait \U0001f600','usual fonts cannot draw')]:
            with self.subTest(reason=reason):
                cap['text'] = text
                out = self.command(good=False)
                self.assertIn('captions[0]',out)
                self.assertIn(reason,out)
        cap['text'] = 'Café — 水'
        self.command(env=dict(os.environ,PYTHONIOENCODING='cp1252'))

    def test_bounds(self):
        cases = [('width',14,'16'),('width',7682,'7680'),('height',14,'16'),('height',4322,'4320'),
                 ('width',17,'even'),('height',17,'even'),('fps',0,'1'),('fps',121,'120'),
                 ('video',[{'card':'card.png','seconds':1}]*501,'500'),('video',[{'card':'card.png','seconds':3600.01}],'3600')]
        base = self.edit.copy()
        for key,val,reason in cases:
            with self.subTest(key=key,reason=reason):
                self.edit = dict(base,**{key:val})
                self.assertIn(reason,self.command(good=False))
        self.edit.update(width=7680,height=4320,fps=120,video=[{'card':'card.png','seconds':3600}])
        self.command()

    def test_music_ramps(self):
        self.edit['video'] = [{'clip':'one.mp4','in':0,'out':3}]
        loud = [{'from':1,'to':2,'gain':1}]
        self.edit['audio'] = {'clips':0,'music':[{'file':'tone.wav','gain':0.1,'loud':loud}]}
        path = self.render()
        full = self.rms(path,1.4,0.024)
        for at in (1.014,1.962):
            ratio = self.rms(path,at,0.021)/full
            with self.subTest(at=at): self.assertTrue(0.35 < ratio < 0.8,(at,ratio))
        loud.append({'from':0.8,'to':1.2,'gain':0.5})
        self.assertIn('overlap',self.command(good=False))

    def test_anamorphic(self):
        ff('-f','lavfi','-i','color=black:s=160x180:r=25:d=1','-vf','drawbox=x=60:y=50:w=40:h=80:color=white:t=fill,setsar=2/1',self.root/'change.mp4')
        self.edit['video'] = [{'clip':'change.mp4','in':0,'out':1}]
        frame = self.pixels(self.render(),0.4,'320:180:0:0')
        self.assertAlmostEqual(sum(v>128 for v in frame[90*320:91*320]),80,delta=2)
        self.assertAlmostEqual(sum(v>128 for v in frame[160::320]),80,delta=2)

    def test_font_search(self):
        from assemble import caption_font
        folder = self.root/'fonts'; folder.mkdir()
        env = dict(os.environ,SEEDANCE_FONT_DIR=str(folder)); env.pop('SEEDANCE_FONT',None)
        self.edit['captions'] = [{'text':'Wait','start':0,'end':1}]
        with self.subTest(case='empty directory'):
            self.assertIn('SEEDANCE_FONT',self.command('render',good=False,env=env))
        # Test discovery, not font rendering: a file marker is enough for the lookup.
        candidate = folder/'DejaVuSans.ttf'; candidate.touch()
        with mock.patch.dict(os.environ,env,clear=True): self.assertEqual(caption_font(),candidate)

    def test_publish_fallback_and_cleanup(self):
        from assemble import Edit, render
        self.command()
        edit = Edit(self.root/'edit.json')
        path = self.root/'post/edit.mp4'
        with mock.patch('os.link',side_effect=OSError('no hard links on this volume')):
            render(edit,False)
        self.assertTrue(path.is_file())
        self.assertTrue(path.with_suffix('.measures.json').is_file())
        self.assertGreater(path.stat().st_size,500)
        path.unlink(); path.with_suffix('.measures.json').unlink()
        def race(src,dst):
            Path(dst).write_bytes(b'existing export')
            raise FileExistsError('other render won')
        with mock.patch('os.link',side_effect=race), self.assertRaisesRegex(ValueError,'new name'):
            render(edit,False)
        self.assertEqual(path.read_bytes(),b'existing export')
        # Existing destination wins even before the reviewed-take check, not just at publish.
        (self.root/'film.json').unlink()
        self.assertIn('new name',self.command('render',good=False))
        self.assertEqual(list(path.parent.iterdir()),[path])

    def test_fallback_race_and_interrupt(self):
        from assemble import Edit, render
        self.command()
        edit = Edit(self.root/'edit.json')
        path = self.root/'post/edit.mp4'
        def unsupported(src,dst):
            if not Path(dst).exists(): Path(dst).write_bytes(b'other writer')
            raise OSError('unsupported')
        with mock.patch('os.link',side_effect=unsupported), self.assertRaisesRegex(ValueError,'new name'):
            render(edit,True)
        draft = path.with_stem('edit_draft')
        self.assertEqual(draft.read_bytes(),b'other writer')
        with mock.patch('os.link',side_effect=OSError('unsupported')), mock.patch('shutil.copyfileobj',side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            render(edit,False)
        self.assertEqual(list(path.parent.iterdir()),[draft])

    def test_encoded_transient(self):
        ff('-f','lavfi','-i',"aevalsrc='0.06*sin(2*PI*440*t)+0.88*between(t,1.3,1.303)*sin(2*PI*6000*t)':s=48000:d=3",self.root/'pulse.wav')
        self.edit['video'] = [{'clip':'one.mp4','in':0,'out':3}]
        self.edit['audio'] = {'clips':0,'extra':[{'file':'pulse.wav','at':0,'gain':1}]}
        p = self.render()
        log = subprocess.run(['ffmpeg','-i',p,'-vn','-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr
        peak = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS',log)[-1])
        self.assertLessEqual(peak,-1.4)
        self.assertAlmostEqual(json.loads(p.with_suffix('.measures.json').read_text())['true_peak_db'],peak,delta=0.2)

    def test_hard_peak_on_encoded_burst(self):
        # A 20 ms treble burst above a quiet bed. AAC moves the peak on re-encode.
        ff('-f','lavfi','-i',"aevalsrc='0.04*sin(2*PI*440*t)+0.91*between(t,1.3,1.32)*sin(2*PI*9500*t)':s=48000:d=4",self.root/'burst.wav')
        self.edit['video'] = [{'card':'card.png','seconds':4}]
        self.edit['audio'] = {'clips':0,'extra':[{'file':'burst.wav','at':0,'gain':1}]}
        text = self.command('render')
        path = self.root/'post/edit.mp4'
        log = subprocess.run(['ffmpeg','-i',path,'-vn','-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True,check=True).stderr
        peak = float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS',log)[-1])
        loudness = float(re.findall(r'I:\s+(-?[\d.]+) LUFS',log)[-1])
        self.assertLessEqual(peak,-1.5)
        self.assertLess(loudness,-15)
        report = json.loads(path.with_suffix('.measures.json').read_text())
        self.assertAlmostEqual(report['true_peak_db'],peak,delta=0.2)
        self.assertIs(report['loudness_limited_by_peak'],True)
        self.assertIn(f'{-14-loudness:.1f} LU',text)
        self.assertIn('peaks are high for its loudness',text)

    def test_correction_then_repeated_attenuation(self):
        from assemble import Edit, render
        self.command()
        # Emulate encoder peak movement at the meter boundary; measure actual AAC gain between passes.
        readings = iter([(-16,-6),(-14,-0.5),(-15.2,-1.3),(-15.6,-1.8)])
        levels = []
        def meter(path):
            levels.append(20*math.log10(self.rms(path,0.5)))
            integrated,peak = next(readings)
            return {'input_i':integrated,'input_tp':peak}
        with mock.patch('assemble.encoded_levels',side_effect=meter): render(Edit(self.root/'edit.json'),False)
        self.assertEqual(len(levels),4)
        for step,db in enumerate((2.0,-1.2,-0.4)):
            self.assertAlmostEqual(levels[step+1]-levels[step],db,delta=0.15)
        report = json.loads((self.root/'post/edit.measures.json').read_text())
        self.assertIs(report['loudness_limited_by_peak'],True)
        self.assertEqual(report['true_peak_db'],-1.8)

    def test_ebu_boundary_precision(self):
        # Both tones round to -1.5 in the EBU summary, but only one is under the limit.
        from assemble import encoded_levels
        for amplitude in (0.844,0.839):
            with self.subTest(amplitude=amplitude):
                path = self.root/f'boundary{amplitude}.flac'
                ff('-f','lavfi','-i',f'aevalsrc={amplitude}*sin(2*PI*1000*t):s=48000:d=1','-c:a','flac',path)
                peak = encoded_levels(path)['input_tp']
                self.assertEqual(peak > -1.5,20*math.log10(amplitude) > -1.5)

    def test_uncontainable_peak_is_not_published(self):
        from assemble import Edit, render
        self.command()
        # Inject a persistent reading at the external meter; exercise the real encoder and publication path.
        with mock.patch('assemble.encoded_levels',return_value={'input_i':-18,'input_tp':-1.0}) as meter:
            with self.assertRaisesRegex(ValueError,'three attenuation passes'):
                render(Edit(self.root/'edit.json'),False)
            self.assertEqual(meter.call_count,4)  # initial encode, then exactly three attenuations
        self.assertEqual(list((self.root/'post').iterdir()),[])

    def test_post_encode_gain(self):
        # The late, louder passage makes the first loudnorm pass undershoot despite ample peak headroom.
        ff('-f','lavfi','-i',"aevalsrc='0.3*sin(2*PI*330*t)*(0.2+0.8*gte(t,4))':s=48000:d=6",self.root/'step.wav')
        self.edit['video'] = [{'card':'card.png','seconds':6}]
        self.edit['audio'] = {'clips':0,'extra':[{'file':'step.wav','at':0,'gain':1}]}
        p = self.render()
        report = json.loads(p.with_suffix('.measures.json').read_text())
        log = subprocess.run(['ffmpeg','-i',p,'-vn','-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr
        measured = float(re.findall(r'I:\s+(-?[\d.]+) LUFS',log)[-1])
        self.assertAlmostEqual(measured,-14,delta=0.5)
        self.assertAlmostEqual(report['integrated_lufs'],measured,delta=0.2)
        self.assertIs(report['loudness_limited_by_peak'],False)

    def test_correction_limits(self):
        from assemble import correction
        self.assertIsNone(correction(-14,-14.2,-4))
        self.assertAlmostEqual(correction(-14,-15,-5),1)
        self.assertLessEqual(correction(-14,-14.1,-1.2),-0.3)
        self.assertAlmostEqual(correction(-14,-16,-1.2),-0.5)
        self.assertIsNone(correction(-14,-16,-1.7))
        self.assertIsNone(correction(-14,-15,-3.49))
        self.assertEqual(correction(-14,-15,-3.5),1)
        # Shorter than an integrated meter block: no gain target, only reduce excessive peaks.
        self.assertIsNone(correction(-14,-math.inf,-3))
        self.assertLessEqual(correction(-14,-math.inf,-0.5),-1)

    def test_quiet_and_muted(self):
        self.edit['audio']['clips'] = 0.0001
        text = self.command('render',good=False)
        for s in ('nearly silent','noise','audio.clips','music','lower'): self.assertIn(s,text)
        self.edit['audio']['clips'] = 0
        self.assertIn('rendering silence',self.command('render'))
        self.assertLess(self.rms(self.root/'post/edit.mp4',0.4),0.0001)

    def test_extra_gain(self):
        self.edit['video'] = [{'clip':'one.mp4','in':0,'out':3}]
        self.edit['audio'].update(clips=0,extra=[{'file':'tone.wav','gain':0.6,'at':0.4}, {'file':'tone.wav','gain':1.2,'at':1.8}])
        path = self.render()
        first,second = self.rms(path,0.5),self.rms(path,1.9)
        self.assertGreater(first,0.01)
        self.assertGreater(second,0.01)
        self.assertAlmostEqual(second/first,2,delta=0.1)

    def test_timeline(self):
        (self.root/'film.json').write_text('{"scenes":[{"id":"first","seconds":4}]}')
        self.edit.update(overlays=[{'image':'tile.png','x':0,'y':0,'start':0,'end':1}],
                         captions=[{'text':'Check it.', 'start':0.2,'end':0.8}])
        self.edit['audio'].update(music=[{'file':'tone.wav','gain':0.5,'loud':[{'from':1,'to':2,'gain':1}]}],
                                  extra=[{'file':'tone.wav','gain':1,'at':0.5}])
        text = self.command()
        for expected in ['one.mp4: 0.4 to 1.4 -> 0 to 1', 'two.mp4: 0 to 0.8 -> 1 to 1.8',
                         'card.png: 0 to 0.4 -> 1.8 to 2.2', 'tile.png: 0 to 1', 'Check it.: 0.2 to 0.8',
                         'tone.wav: 0 to 2.2','1 to 2','tone.wav: 0.5 to 0.9','Edit: 2.2 s','planned: 4 s']:
            self.assertIn(expected, text)
        self.edit['captions'] = []  # Caption rendering is tested separately when a font is available.
        self.command('render','--draft')
        report = json.loads((self.root/'post/edit_draft.measures.json').read_text())
        self.assertEqual(report['overlays'],self.edit['overlays'])
        self.assertEqual(report['captions'],self.edit['captions'])
        self.assertEqual(report['audio'],self.edit['audio'])


if __name__ == '__main__':
    unittest.main()
