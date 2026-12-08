"""Exercise Motion commands with generated media and an offline gateway."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('motion.py').resolve()
STUB = r'''// video upload krea; video motion create krea; video motion export krea
const fs=require('fs'), path=require('path'), base=process.env.MOTION_FIXTURE;
exports.capabilities=['motion-saved-version'];
exports.run=async (args,print)=>{
 fs.appendFileSync(path.join(base,'calls'),JSON.stringify(args)+'\n');
 const op=args[0]==='motion'?args[1]:args[0], cfg=JSON.parse(fs.readFileSync(path.join(base,'reply')));
 if(cfg.traceClaim===op){ const p=path.join(base,'film','post','motion','project.json'); fs.writeFileSync(path.join(base,'claim'),fs.existsSync(p)?fs.readFileSync(p):'{}'); }
 if(cfg.fail===op) throw Object.assign(Error('stub refusal'),{code:cfg.code});
 let data=cfg[op];
 if(op==='upload') data={route:'krea',assetUrl:'https://assets.krea.ai/'+path.basename(args[2])+'?v='+args[4]};
 if(op==='contact') fs.writeFileSync(args.at(-1),'sheet',{flag:'wx'});
 if(cfg.hold===op){ const deadline=Date.now()+10000; while(!fs.existsSync(path.join(base,'release'))&&Date.now()<deadline) await new Promise(r=>setTimeout(r,25)); }
 print(JSON.stringify(data));
};'''
PROJECT='file:11111111-2222-3333-4444-555555555555'


def ff(*args):
    return subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', *args], check=True,
        capture_output=True, timeout=30).stdout

class MotionTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.assets = Path(tmp.name)
        ff('-f', 'lavfi', '-i', 'color=blue:s=320x180:r=25:d=2', '-f', 'lavfi', '-i',
            'sine=d=2', cls.assets / 'one.mp4')
        ff('-f', 'lavfi', '-i', 'testsrc2=s=320x180:r=25:d=2', cls.assets / 'two.mp4')
        for name, size in [('card', '320x180'), ('tile', '40x20')]:
            ff('-f', 'lavfi', '-i', 'color=green:s=' + size, '-frames:v', '1', cls.assets / (name + '.png'))
        ff('-f', 'lavfi', '-i', 'sine=d=0.4', cls.assets / 'tone.wav')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / 'film'
        shutil.copytree(self.assets, self.root)
        self.folder = self.root / 'post/motion'
        self.path = self.root / 'edit.json'
        self.js = self.base / 'src/video/command.js'
        self.js.parent.mkdir(parents=True)
        self.js.write_text(STUB)
        self.env = dict(os.environ, DSHPROXY_ROOT=str(self.base), MOTION_FIXTURE=str(self.base),
            PYTHONDONTWRITEBYTECODE='1')
        self.edit = {'width': 320, 'height': 180, 'fps': 25, 'output': 'post/cut.mp4',
            'audio': {'clips': 1, 'music': [{'file': 'tone.wav', 'gain': 0.1}]}, 'video': [{'clip': 'one.mp4',
            'in': 0.4, 'out': 1.4}, {'clip': 'two.mp4', 'in': 0, 'out': 0.6}, {'card': 'card.png',
            'seconds': 0.4}], 'overlays': [{'image': 'tile.png', 'x': 10, 'y': 5, 'start': 0.1,
            'end': 0.8}, {'image': 'tile.png', 'x': 40, 'y': 10, 'start': 0.8, 'end': 1.4, 'fade_in': 0.1,
            'fade_out': 0.1}], 'captions': [{'text': 'One word', 'start': 0.2, 'end': 0.6},
            {'text': 'Across cut', 'start': 0.8, 'end': 1.2}]}
        self.reply = {}
        self.sync()

    def sync(self):
        self.path.write_text(json.dumps(self.edit))
        (self.base / 'reply').write_text(json.dumps(self.reply))

    def calls(self):
        p = self.base / 'calls'
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def run_cmd(self, cmd, *args, good=True):
        self.sync()
        r = subprocess.run([sys.executable, SCRIPT, cmd, self.path, *args], capture_output=True,
            text=True, env=self.env, timeout=45)
        text = r.stdout + r.stderr
        self.assertNotIn('Traceback', text)
        self.assertEqual(r.returncode == 0, good, text)
        return text

    def digest(self, name):
        return hashlib.sha256((self.root / name).read_bytes()).hexdigest()

    def document(self):
        names = ['one.mp4', 'two.mp4', 'card.png', 'tile.png']
        asset = {f'a{i}': dict(id=f'a{i}', kind='video' if i <= 2 else 'image', name=n,
            url='https://assets.krea.ai/' + n + '?v=' + self.digest(n)) for i, n in enumerate(names, 1)}
        layers = {}
        scenes = []
        for i, (name, seconds, items) in enumerate([(names[0], 1, ['clip', 'ov1',
            'ov2', 'cap1', 'cap2']), (names[1], 0.6, ['clip', 'ov2', 'cap2']), (names[2], 0.4,
            ['card'])], 1):
            s = f's{i}'
            ids = [s + '_' + item for item in items]
            scenes.append(dict(id=s, name=name, duration=seconds, background='#000000', layers=ids))
            props = dict(asset=f'a{i}', x=160, y=90, w=320, h=180, fit='contain')
            if i < 3:
                props.update(volume=0, startAt=0.4 if i == 1 else 0)
            layers[ids[0]] = dict(id=ids[0], type='video' if i < 3 else 'image', scene=s, props=props)
        for id, s, a, b, x, y, keys in [('s1_ov1', 's1', 0.08, 0.8, 30, 15, []), ('s1_ov2',
            's1', 0.8, 1, 60, 20, [(0.8, 0), (0.88, 1)]), ('s2_ov2', 's2', 0, 0.4, 60, 20, [(0.28,
            1), (0.4, 0)])]:
            row = dict(id=id, scene=s, type='image', props=dict(asset='a4', x=x, y=y, w=40, h=20, fit='contain'))
            row.update({'in': a, 'out': b})
            layers[id] = row
            if keys:
                row['anim'] = {'opacity': [dict(t=keys[0][0], v=keys[0][1], e='kreaOut'),
                    dict(t=keys[1][0], v=keys[1][1])]}
        for id, s, a, b, text in [('s1_cap1', 's1', 0.2, 0.6, 'One word'), ('s1_cap2',
            's1', 0.8, 1, 'Across cut'), ('s2_cap2', 's2', 0, 0.2, 'Across cut')]:
            row = dict(id=id, scene=s, type='text', props=dict(text=text, font='Inter',
                weight=500, size=10, color='#FFFFFF', x=160, y=149.4, align='center', maxWidth=288),
                effects=[dict(type='shadow', x=0, y=3, blur=16, color='rgba(0,0,0,0.6)')])
            row.update({'in': a, 'out': b})
            layers[id] = row
            if s == 's1':
                row['textAnim'] = {'unit': 'word', 'stagger': 0.12, 'duration': 0.28,
                    'start': 0, 'from': {'opacity': 0, 'y': 8, 'blur': 8}}
        return dict(width=320, height=180, fps=25, background='#000000', assets=asset,
            scenes=scenes, layers=layers)

    def prepared(self):
        self.folder.mkdir(parents=True)
        self.doc = self.folder / 'doc.json'
        self.doc.write_text(json.dumps(self.document()))
        (self.folder / 'uploads.json').write_text(json.dumps({a['name']: dict(url=a['url'],
            sha256=self.digest(a['name'])) for a in self.document()['assets'].values()}))
        self.project = self.folder / 'project.json'
        self.replies()

    def replies(self):
        self.reply.update(create=dict(project=PROJECT, revision=1, url='https://editor.krea.ai/test',
            name='Film cut', duration=2), lint=dict(project=PROJECT, revision=1, issues=[]),
            contact=dict(project=PROJECT, revision=1, errors={}, times=[0, 1]), export=dict(id='job-1',
            status='queued'), balance={'compute_units': {'total': 20}})

    def project_fixture(self):
        self.prepared()
        self.project.write_text(json.dumps(dict(project=PROJECT, revision=1, created_revision=1, outcome='created',
            sha256=hashlib.sha256(self.doc.read_bytes()).hexdigest(), history=[])))

    def checked(self):
        self.project_fixture()
        self.rec(checked=dict(revision=1, clean=True), pinned=dict(project=PROJECT,revision=1,version=7))
        self.reviewed_film()

    def reviewed_film(self):
        (self.root / 'film.json').write_text('{"scenes":[{"id":"demo","seconds":2}]}')
        for i, name in enumerate(['one.mp4', 'two.mp4'], 1):
            take = self.root / f'runs/demo/take{i}'
            take.mkdir(parents=True)
            (take / 'status.json').write_text(json.dumps(dict(status='completed', clip=name)))
            (take / 'review.md').write_text('Answer: yes\n' * 10 + 'Verdict: keep\n')
            (take / 'measures.json').write_text(json.dumps(dict(sha256=self.digest(name))))

    def rec(self, **changes):
        row = json.loads(self.project.read_text())
        row.update(changes)
        self.project.write_text(json.dumps(row))

    def export_cmd(self, *extra, by='Editor now approves this export', good=True):
        return self.run_cmd('export', '--size', '720p', '--by', by, *extra, good=good)

    def test_approval_words(self):
        self.checked()
        for words in ('ok ok ok ok', 'ok OK Ok oK!', 'one two three 123 !!!'):
            with self.subTest(words=words):
                self.rec(exports=[])
                self.assertIn('distinct', self.export_cmd(by=words, good=False))
        prior = dict(outcome='sent', by='Editor once approved this')
        for exports, history in [([prior], []), ([], [{'exports':[prior]}])]:
            with self.subTest(history=history):
                self.rec(exports=exports, history=history)
                self.assertIn('new words', self.export_cmd(*(['--another'] if exports else []),
                    by='  EDITOR  ONCE approved  THIS ', good=False))
        self.assertEqual(self.calls(), [])

    def test_export_gates(self):
        self.checked()
        self.assertIn('words', self.export_cmd(by='only three words', good=False))
        self.rec(checked={})
        self.assertIn('check', self.export_cmd(good=False))
        self.rec(checked=dict(clean=False, revision=1))
        self.assertIn('check', self.export_cmd(good=False))
        self.rec(checked=dict(clean=True, revision=0))
        self.assertIn('check', self.export_cmd(good=False))
        self.rec(checked=dict(clean=True, revision=1))
        t = self.root / 'runs/demo/take1'
        (t / 'review.md').write_text('Answer: yes\n' * 10 + 'Verdict: rejected')
        self.assertIn('reviewed', self.export_cmd(good=False))
        (t / 'review.md').write_text('Answer: yes\n' * 10 + 'Verdict: keep')
        (t / 'measures.json').write_text('{}')
        self.assertIn('hash', self.export_cmd(good=False))
        (t / 'measures.json').write_text('{"sha256":"old"}')
        self.assertIn('review', self.export_cmd(good=False))
        (self.root / 'film.json').unlink()
        self.assertIn('film.json', self.export_cmd(good=False))
        self.assertEqual(self.calls(), [])

    def test_pin_inspected_revision(self):
        self.project_fixture(); self.reviewed_film(); self.run_cmd('check')
        self.assertIn('verified saved version',self.export_cmd(good=False)); self.assertEqual(self.export_count(),0)
        self.reply.update(fail='pin',code='KREA_BAD_REQUEST')
        self.assertIn('not sent',self.run_cmd('pin','--by','Please save inspected version',good=False))
        self.reply.pop('fail'); self.reply['pin']=dict(project=PROJECT,revision=1,version=19)
        self.run_cmd('pin','--by','Please save inspected version')
        self.assertEqual(self.calls()[-1],['motion','pin','krea',PROJECT,'--revision','1'])
        self.export_cmd(); self.assertIn('19',self.calls()[-1])

    def refuse_bad_pin(self, **diff):
        self.project_fixture(); self.run_cmd('check')
        self.reply['pin']=dict(dict(project=PROJECT,revision=1,version=19),**diff)
        pinargs=('pin','--by','Please save inspected revision')
        self.assertIn('verified saved version',self.run_cmd(*pinargs,good=False))
        self.assertFalse(json.loads(self.project.read_text()).get('pinned'))
        self.assertIn('unconfirmed',self.run_cmd(*pinargs,good=False))
        self.assertEqual(sum(row[:2]==['motion','pin'] for row in self.calls()),1)

    def test_pin_wrong_project(self): self.refuse_bad_pin(project='wrong')
    def test_pin_wrong_revision(self): self.refuse_bad_pin(revision=8)
    def test_pin_bool_version(self): self.refuse_bad_pin(version=True)

    def test_pin_retry_only_after_known_refusal(self):
        self.replies()
        for step in ('upload','build','create','check'): self.run_cmd(step)
        pinargs=('pin','--by','Please save inspected revision')
        self.reply.update(fail='pin',code='KREA_LOGIN_REQUIRED')
        self.assertIn('not sent',self.run_cmd(*pinargs,good=False))
        self.reply.update(fail='pin',code='KREA_UNCERTAIN')
        self.assertIn('unknown',self.run_cmd(*pinargs,good=False).lower(), 'a known refusal must release the save claim')
        self.reply.pop('fail'); self.reply['pin']=dict(project=PROJECT,revision=1,version=19)
        self.assertIn('unconfirmed',self.run_cmd(*pinargs,good=False))
        self.assertEqual(sum(row[:2]==['motion','pin'] for row in self.calls()),2)

    def test_missing_immutable_capability(self):
        self.checked(); self.js.write_text(STUB.replace("['motion-saved-version']",'[]'))
        self.export_cmd(good=False); self.assertEqual(self.export_count(),0)

    def test_export(self):
        self.checked()
        self.reply['lint']['revision'] = 2
        self.assertIn('edit.json', self.export_cmd(good=False))
        self.assertNotIn('export', [c[1] for c in self.calls()])
        self.reply['lint']['revision'] = 1
        text = self.export_cmd()
        self.assertIn('cannot be quoted', text)
        self.assertIn('balance', text)
        self.assertIn('revision', text)
        self.assertEqual(self.calls()[-1][4:6],['--version','7'],'export must use the saved version number')
        self.assertEqual(self.calls()[-3:], [['balance', 'krea'], ['motion', 'lint',
            'krea', PROJECT], ['motion', 'export', 'krea', PROJECT, '--version', '7', '--size', '720p', '--confirm-charge']])
        rec = json.loads(self.project.read_text())['exports'][0]
        self.assertEqual((rec['id'], rec['revision'], rec['before'], rec['by']),
            ('job-1', 1, 20, 'Editor now approves this export'))
        n = len(self.calls())
        self.assertIn('--another', self.export_cmd(good=False))
        self.assertIn('new words', self.export_cmd('--another', good=False))
        self.assertEqual(len(self.calls()), n)
        self.export_cmd('--another', by='Please send one more export')
        self.assertEqual(len(json.loads(self.project.read_text())['exports']), 2)

    def export_count(self):
        return sum(c[:2] == ['motion', 'export'] for c in self.calls())

    def assert_timing_refusal(self):
        text = self.export_cmd(by='I accept the caption timing', good=False)
        self.assertEqual(self.export_count(), 0)
        for part in ('1 caption is up for less time than Krea advises for reading', 'contact sheet',
                     'user accepts', '--accept-caption-timing'):
            self.assertIn(part, text)

    def test_export_recorded_caption_advice(self):
        self.checked()
        self.reply['lint']['issues'] = [self.advice()]
        self.run_cmd('check')
        self.reply['lint']['issues'] = []
        self.assert_timing_refusal()
        text = self.export_cmd('--accept-caption-timing', by='I accept the CAPTION timing')
        self.assertEqual(self.export_count(), 1)
        row = json.loads(self.project.read_text())['exports'][0]
        self.assertEqual(row.get('accepted_caption_timing'), [])
        self.assertEqual(row.get('recorded_caption_timing'), [dict(sceneId='s1', t=0.2, message='Read this line')])
        self.assertIn('1 in the check, 0 in the read just before the send', text)

    def test_export_changed_caption_advice(self):
        self.checked()
        self.reply['lint']['issues'] = [self.advice()]
        self.run_cmd('check')
        self.reply['lint']['issues'].append(self.advice('s2', 0))
        text = self.export_cmd('--accept-caption-timing', by='I accept the caption timing')
        self.assertIn('1 in the check, 2 in the read just before the send', text)
        self.assertEqual(self.export_count(), 1)
        self.assertEqual(json.loads(self.project.read_text())['exports'][0].get('accepted_caption_timing'),
            [dict(sceneId='s1', t=0.2, message='Read this line'), dict(sceneId='s2', t=0, message='Read this line')])

    def test_export_live_caption_refusal(self):
        self.checked()
        self.reply['lint']['issues'] = [self.advice()]
        self.assert_timing_refusal()

    def test_export_live_caption_acceptance(self):
        self.checked()
        self.reply['lint']['issues'] = [self.advice()]
        text = self.export_cmd('--accept-caption-timing', by='I accept the Caption timing')
        self.assertEqual(self.export_count(), 1)
        self.assertIn('0 in the check, 1 in the read just before the send', text)
        self.assertEqual(json.loads(self.project.read_text())['exports'][0].get('recorded_caption_timing'), [])
        self.assertEqual(json.loads(self.project.read_text())['exports'][0].get('accepted_caption_timing'),
                         [dict(sceneId='s1', t=0.2, message='Read this line')])

    def test_export_caption_option_blocks(self):
        self.checked()
        by = 'I accept the caption timing'
        for kind, severity in [('craft:text-never-shows', 'warn'), ('craft:reading-time', 'error'),
                               ('craft:reading-time', 'warning'), ('craft:reading-time', 'WARN'),
                               ('craft:reading-time', None)]:
            with self.subTest(kind=kind, severity=severity):
                self.reply['lint']['issues'] = [self.advice(), dict(kind=kind, severity=severity)]
                self.assertIn('latest lint', self.export_cmd('--accept-caption-timing', by=by, good=False))
                self.assertEqual(self.export_count(), 0)
                self.run_cmd('check')
                self.reply['lint']['issues'] = []
                self.assertIn('Run check', self.export_cmd('--accept-caption-timing', by=by, good=False))
                self.assertEqual(self.export_count(), 0)
                self.run_cmd('check')
        self.reply['contact']['errors'] = {'s1_clip': {'message': 'cannot draw'}}
        self.reply['lint']['issues'] = [self.advice()]
        self.run_cmd('check')
        self.assertIn('Run check', self.export_cmd('--accept-caption-timing', by=by, good=False))
        self.assertEqual(self.export_count(), 0)

    def test_caption_advice_unchanged(self):
        self.checked()
        self.reply['lint']['issues'] = [self.advice()]
        self.run_cmd('check')
        text = self.export_cmd('--accept-caption-timing', by='I accept the caption timing')
        self.assertIn("Caption timing was accepted against Krea's advice for 1 caption.", text)
        row = json.loads(self.project.read_text())['exports'][0]
        for key in ('accepted_caption_timing', 'recorded_caption_timing'):
            self.assertEqual(row.get(key), [dict(sceneId='s1', t=0.2, message='Read this line')])

    def test_caption_approval_words(self):
        self.checked()
        for recorded in (False, True):
            with self.subTest(recorded=recorded):
                self.reply['lint']['issues'] = [self.advice()] if recorded else []
                self.run_cmd('check')
                self.reply['lint']['issues'] = [] if recorded else [self.advice()]
                text = self.export_cmd('--accept-caption-timing', by='I approved the recaption work', good=False)
                self.assertIn("user's words must say that they accept the caption timing", text)
                self.assertEqual(self.export_count(), 0)

    def test_caption_advice_bad_record(self):
        self.checked()
        for bad in ('', 'one caption', {}, None):
            with self.subTest(bad=bad):
                self.rec(checked=dict(clean=True, revision=1, caption_timing_advice=bad))
                text = self.export_cmd('--accept-caption-timing', by='I accept the caption timing', good=False)
                self.assertIn('Run check again', text)
                self.assertEqual(self.export_count(), 0)

    def test_export_caption_option_without_advice(self):
        self.checked()
        text = self.export_cmd('--accept-caption-timing')
        self.assertNotIn('timing was accepted', text)
        row = json.loads(self.project.read_text())['exports'][0]
        self.assertNotIn('accepted_caption_timing', row)
        self.assertNotIn('recorded_caption_timing', row)
        self.assertEqual(self.export_count(), 1)

    def test_unknown_export(self):
        self.checked()
        self.reply.update(fail='export', code='KREA_REFUSED')
        self.assertIn('not sent', self.export_cmd(good=False).lower())
        for i, code in enumerate(['', 'FUTURE_ERROR']):
            self.reply['code'] = code
            text = self.export_cmd(*(['--another'] if i else []), by=f'Please export this version {i}', good=False)
            self.assertIn('OUTCOME UNKNOWN', text)
            self.assertIn('Krea library', text)
            n = len(self.calls())
            self.assertIn('--another', self.export_cmd(good=False))
            self.assertEqual(len(self.calls()), n)
            self.assertEqual(json.loads(self.project.read_text())['exports'][-1]['outcome'], 'unknown')

    def test_upload_lock(self):
        import time
        self.reply['hold']='upload'
        self.sync()
        p=subprocess.Popen([sys.executable,SCRIPT,'upload',self.path],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=self.env)
        try:
            end=time.monotonic()+8
            while not self.calls() and p.poll() is None and time.monotonic()<end: time.sleep(0.03)
            self.assertTrue(self.calls(),'First upload never reached the held gateway call')
            del self.reply['hold']  # The first call holds its captured config; contenders do not wait in the stub.
            for command in ('upload','build'):
                with self.subTest(command=command):
                    text=self.run_cmd(command,good=False)
                    self.assertIn('Motion',text)
                    self.assertNotIn('image step',text)
        finally:
            (self.base/'release').touch()
            text=p.communicate(timeout=15)[0]
        self.assertEqual(p.returncode,0,text)
        self.assertEqual(len(self.calls()),4)
        self.assertEqual(set(json.loads((self.folder/'uploads.json').read_text())),{'one.mp4','two.mp4','card.png','tile.png'})

    def test_overlapping_exports(self):
        import time
        self.checked()
        self.reply['hold'] = 'export'
        self.sync()
        args = [sys.executable, SCRIPT, 'export', self.path, '--size', '720p', '--by', 'Please export the film']
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=self.env)
        try:
            end = time.monotonic() + 8
            while time.monotonic() < end and (not any((c[:2] == ['motion', 'export'] for c in self.calls()))) and (p.poll() is None):
                time.sleep(0.03)
            self.assertTrue(any((c[:2] == ['motion', 'export'] for c in self.calls())),
                'First export never reached the held gateway call')
            claimed=json.loads(self.project.read_text()).get('exports', [])
            self.assertEqual([(r['outcome'],r['before'],r['by']) for r in claimed], [('unknown',20,'Please export the film')])
            self.export_cmd('--another', by='A second overlapping approval', good=False)
        finally:
            (self.base / 'release').touch()
            text = p.communicate(timeout=12)[0]
        self.assertEqual(p.returncode, 0, text)
        self.assertEqual(sum((c[:2] == ['motion', 'export'] for c in self.calls())), 1)

    def test_old_gateway_export(self):
        self.checked()
        self.js.write_text(STUB.replace('video motion export krea', 'unsupported'))
        self.assertIn('assemble.py render', self.export_cmd(good=False))
        self.assertEqual(self.calls(), [])

    def sent(self):
        self.checked()
        self.rec(exports=[dict(outcome='sent', project=PROJECT, id='job-1', size='720p', before=20)])
        self.download_reply()

    def download_reply(self):
        self.reply.update(status=dict(id='job-1', status='completed', outputUrl='https://example.invalid/export'),
            balance={'compute_units': {'total': 16.25}})
        self.env.update(PYTHONPATH=str(self.base), FIXTURE_MP4=str(self.root / 'two.mp4'))
        (self.base / 'sitecustomize.py').write_text("import urllib.request,os\ndef offline(self,url,*a,**kw):\n assert str(url)=='https://example.invalid/export'\n return open(os.environ['FIXTURE_MP4'],'rb')\nurllib.request.OpenerDirector.open=offline\n")

    def test_whole_film(self):
        self.replies()
        self.reviewed_film()
        self.download_reply()
        self.reply['balance']['compute_units']['total'] = 999.125
        # This is also a valid final output name. Keep the saved provider picture separate.
        self.edit['output'] = 'post/motion/picture_1.mp4'
        for step in ('upload', 'build', 'create', 'check'):
            self.run_cmd(step)
        self.assertIn('verified saved version',self.export_cmd(good=False))
        self.reply['pin']=dict(project=PROJECT,revision=1,version=7)
        self.run_cmd('pin','--by','Please save inspected revision')
        self.export_cmd()
        self.reply['balance']['compute_units']['total'] = 995.125
        self.run_cmd('collect')
        report = json.loads((self.folder / 'picture_1.measures.json').read_text())
        self.assertEqual(report['difference'], 4)
        self.assertTrue(report['has_sound'])
        self.assertEqual((self.folder / 'picture_2.mp4').read_bytes(), (self.root / 'two.mp4').read_bytes())

    def test_insecure_redirect(self):
        self.sent()
        (self.base/'sitecustomize.py').write_text('''import urllib.request as u, os
# Model only the remote 302 and body. Exercise the handler installed on the actual opener.
def redirect(self, url, **kw):
    handler = next(h for h in self.handlers if isinstance(h, u.HTTPRedirectHandler))
    handler.redirect_request(u.Request(url), None, 302, 'Found', {}, 'http://example.invalid/body')
    return open(os.environ['FIXTURE_MP4'], 'rb')
u.OpenerDirector.open = redirect
''')
        self.assertIn('https', self.run_cmd('collect',good=False))
        self.assertFalse(any(self.folder.glob('picture*.mp4')))

    def test_mux_no_overwrite(self):
        self.sent()
        # Observe the real encoder boundary without replacing its result.
        site=self.base/'sitecustomize.py'
        body=site.read_text()
        site.write_text(body+'''import json, subprocess
run = subprocess.run
def recording(args,*a,**kw):
    if args[0]=='ffmpeg' and '-movflags' in args and str(args[-1]).endswith('film.mp4'):
        with open(os.path.join(os.environ['MOTION_FIXTURE'],'mux_args'),'w') as f: json.dump(list(map(str,args)),f)
    return run(args,*a,**kw)
subprocess.run=recording
''')
        self.run_cmd('collect')
        args=json.loads((self.base/'mux_args').read_text())
        self.assertIn('-n',args)
        self.assertNotIn('-y',args)

    def test_measures_already_exists(self):
        self.sent()
        report=self.root/'post/cut.measures.json'
        report.write_bytes(b'earlier report')
        self.assertIn('exists', self.run_cmd('collect',good=False))
        self.assertEqual(self.calls(),[])
        self.assertFalse((self.root/'post/cut.mp4').exists())
        self.assertEqual(report.read_bytes(),b'earlier report')

    def test_collect_wrong_job(self):
        self.sent()
        self.reply['status']['id']='wrong-job'
        self.assertIn('another job',self.run_cmd('collect',good=False))
        self.assertEqual(self.calls(),[['motion','status','krea','job-1']])

    def test_collect_wrong_project(self):
        self.sent()
        row=json.loads(self.project.read_text())['exports'][0]
        self.rec(exports=[{**row,'project':'file:22222222-2222-3333-4444-555555555555'}])
        self.assertIn('No confirmed job',self.run_cmd('collect',good=False))
        self.assertEqual(self.calls(),[])

    def test_collect_refusals(self):
        self.sent()
        status = self.reply['status']
        status['status'] = 'queued'
        self.assertIn('later', self.run_cmd('collect'))
        self.assertEqual(self.calls(), [['motion', 'status', 'krea', 'job-1']])
        status['status'] = 'completed'
        status['outputUrl'] = 'http://example.invalid/export'
        self.assertIn('https', self.run_cmd('collect', good=False))
        status['outputUrl'] = 'https://example.invalid/export'
        mkv = self.base / 'playable.mkv'
        ff('-i', self.root / 'two.mp4', '-c', 'copy', mkv)
        self.env['FIXTURE_MP4'] = str(mkv)
        self.assertIn('MP4 signature', self.run_cmd('collect', good=False))
        sound = self.base / 'sound.m4a'
        ff('-i', self.root / 'tone.wav', sound)
        self.env['FIXTURE_MP4'] = str(sound)
        self.assertIn('no picture', self.run_cmd('collect', good=False))
        self.env['FIXTURE_MP4'] = str(self.root / 'two.mp4')
        self.env['MOTION_MAX_BYTES'] = '20'
        self.assertIn('limit', self.run_cmd('collect', good=False))
        self.assertEqual(list(self.folder.glob('picture*.mp4')), [])
        del self.env['MOTION_MAX_BYTES']
        short = self.base / 'short.mp4'
        ff('-i', self.root / 'two.mp4', '-t', '1', '-c', 'copy', short)
        self.env['FIXTURE_MP4'] = str(short)
        message = self.run_cmd('collect', good=False)
        self.assertIn('two frames', message)
        self.assertIn('2 s', message)
        for part in ('may have been charged', 'look at', 'build', 'create', 'check', 'new export'):
            self.assertIn(part, message.lower())
        self.assertIn(str(self.folder/'picture_1.mp4'), message)
        calls = self.calls()
        self.env['FIXTURE_MP4'] = str(self.base/'missing-download')
        self.assertEqual(self.run_cmd('collect', good=False), message)
        self.assertEqual(self.calls(), calls)
        self.assertFalse((self.root / 'post/cut.mp4').exists())
        self.assertTrue((self.folder / 'picture_1.mp4').exists())

    def test_collect(self):
        import re
        self.sent()
        text = self.run_cmd('collect')
        self.assertIn('other spending', text.lower())
        path = self.root / 'post/cut.mp4'
        report = json.loads(path.with_suffix('.measures.json').read_text())
        self.assertEqual((report['project'], report['job'], report['size'], report['before'],
            report['after'], report['difference']), (PROJECT, 'job-1', '720p', 20, 16.25, 3.75))
        self.assertTrue(report['has_sound'])
        self.assertEqual(report['audio'], self.edit['audio'])
        packets = lambda p: ff('-i', p, '-map', '0:v:0', '-c', 'copy', '-f', 'streamhash', '-')
        self.assertEqual(packets(path), packets(self.root / 'two.mp4'))
        log = subprocess.run(['ffmpeg', '-i', path, '-vn', '-af', 'ebur128=peak=true',
            '-f', 'null', '-'], capture_output=True, text=True, timeout=30).stderr
        self.assertAlmostEqual(float(re.findall('I:\\s+(-?[\\d.]+) LUFS', log)[-1]), -14, delta=0.5)
        self.assertLessEqual(float(re.findall('Peak:\\s+(-?[\\d.]+) dBFS', log)[-1]), -1.5)
        before = path.read_bytes()
        self.assertIn('exists', self.run_cmd('collect', good=False))
        self.assertEqual(before, path.read_bytes())
        self.assertEqual(len(list(self.folder.glob('picture*.mp4'))), 1)

    def test_collected_gain_and_pickup(self):
        from test_assemble import EditTest
        self.sent()
        self.edit.update(video=[dict(clip='one.mp4', **{'in':0,'out':.6},gain=g) for g in (1,.25)]+[dict(card='card.png',seconds=.8)],captions=[],overlays=[])
        ff('-f','lavfi','-i','sine=f=800:d=0.15','-af','adelay=350,apad=whole_dur=1',self.root/'pickup.wav')
        self.edit['audio']['music']=[dict(file='pickup.wav',gain=1,source_in=.25,at=1.5)]
        self.run_cmd('build'); self.rec(sha256=hashlib.sha256(self.doc.read_bytes()).hexdigest())
        self.run_cmd('collect'); path=self.root/'post/cut.mp4'
        self.assertAlmostEqual(EditTest.rms(path,.8)/EditTest.rms(path,.2),.25,delta=.025)
        self.assertLess(EditTest.rms(path,1.51,.06),.0005)
        self.assertGreater(EditTest.rms(path,1.62,.08),.01)

    def test_audio_end_between_milliseconds(self):
        self.sent()
        self.edit.update(video=[dict(clip='one.mp4', **{'in':0,'out':1.041666})], fps=24, overlays=[], captions=[])
        self.run_cmd('build')
        self.rec(sha256=hashlib.sha256(self.doc.read_bytes()).hexdigest())
        short=self.base/'fraction.mp4'
        ff('-f','lavfi','-i','testsrc2=s=320x180:r=24','-frames:v','25',short)
        self.env['FIXTURE_MP4']=str(short)
        self.run_cmd('collect')
        streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',self.root/'post/cut.mp4'],timeout=30))['streams']
        duration={s['codec_type']:float(s['duration']) for s in streams}
        self.assertLessEqual(duration['audio'],duration['video'])

    def test_sound_within_picture(self):
        self.sent()
        short = self.base/'short.mp4'
        ff('-f','lavfi','-i','testsrc2=s=320x180:r=25:d=1.92',short)
        self.env['FIXTURE_MP4']=str(short)
        self.run_cmd('collect')
        streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',self.root/'post/cut.mp4'],timeout=30))['streams']
        duration={s['codec_type']:float(s['duration']) for s in streams}
        self.assertAlmostEqual(duration['video'],1.92)
        self.assertGreater(duration['audio'],1.90)
        self.assertLessEqual(duration['audio'],duration['video'])

    def test_collect_without_sound(self):
        self.sent()
        self.edit['audio'] = {'clips': 0}
        (self.folder / 'picture_1.mp4').write_bytes(b'preserve')
        self.env['FIXTURE_MP4'] = str(self.root / 'one.mp4')
        self.run_cmd('collect')
        self.assertEqual((self.folder / 'picture_1.mp4').read_bytes(), b'preserve')
        self.assertTrue((self.folder / 'picture_2.mp4').is_file())
        path = self.root / 'post/cut.mp4'
        info = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
            '-of', 'json', path], timeout=30))
        self.assertEqual([s['codec_type'] for s in info['streams']], ['video'])
        self.assertIsNone(json.loads(path.with_suffix('.measures.json').read_text())['true_peak_db'])

    def advice(self, scene='s1', t=0.2):
        return dict(kind='craft:reading-time', severity='warn', sceneId=scene, t=t,
                    message='Read\nthis line', other='not advice data')

    def test_check_caption_advice(self):
        self.project_fixture()
        self.reply['lint']['issues'] = [self.advice(), dict(self.advice('s2', 0), message='x' * 400),
                                        dict(severity='info', message='informational')]
        text = self.run_cmd('check')
        checked = json.loads(self.project.read_text())['checked']
        self.assertTrue(checked['clean'])
        self.assertIs(checked.get('blocking'), False)
        self.assertEqual(checked.get('caption_timing_advice'), [
            dict(sceneId='s1', t=0.2, message='Read this line'),
            dict(sceneId='s2', t=0, message='x' * 240)])
        for issue in self.reply['lint']['issues']:
            self.assertIn(str(issue), text)
        closing = text.rstrip().splitlines()[-1]
        for part in ('2 captions are up for less time than Krea advises for reading',
                     'usual for captions timed to speech', 'contact sheet', 'ask the user whether to accept the timing', '--accept-caption-timing'):
            self.assertIn(part, closing)

    def test_check_mixed_caption_issues(self):
        self.project_fixture()
        self.reply['lint']['issues'] = [self.advice(), dict(kind='craft:text-never-shows', severity='warn')]
        text = self.run_cmd('check')
        checked = json.loads(self.project.read_text())['checked']
        self.assertFalse(checked['clean'])
        self.assertIs(checked.get('blocking'), True)
        self.assertEqual(checked.get('caption_timing_advice'), [dict(sceneId='s1', t=0.2, message='Read this line')])
        self.assertIn('Fix the issues', text)
        self.assertNotIn('--accept-caption-timing', text)
        self.reply['lint']['issues'] = [self.advice()]
        self.reply['contact']['errors'] = {'s1_clip': {'message': 'cannot draw'}}
        text = self.run_cmd('check')
        self.assertIn('cannot draw', text)
        self.assertIn('Fix the issues', text)
        self.assertNotIn('--accept-caption-timing', text)

    def test_check(self):
        self.project_fixture()
        self.reply['lint']['issues'] = [dict(kind='type', severity='info', message='small')]
        self.reply['contact']['errors'] = {}
        self.run_cmd('check')
        first = self.folder / 'contact_rev1_1.jpg'
        staged = Path(self.calls()[-1][-1])
        self.assertEqual(staged.name, first.name)
        self.assertEqual(staged.parent.parent, self.folder)
        self.assertEqual(self.calls(), [['motion', 'lint', 'krea', PROJECT], ['motion',
            'contact', 'krea', PROJECT, '--count', '6', '--output', str(staged)]])
        self.assertTrue(json.loads(self.project.read_text())['checked']['clean'])
        first.write_bytes(b'old')
        self.reply['lint']['issues'][0]['severity'] = 'warn'
        text = self.run_cmd('check')
        self.assertIn('small', text)
        self.assertIn('contact_rev1_2.jpg', text)
        self.assertEqual(first.read_bytes(), b'old')
        self.assertFalse(json.loads(self.project.read_text())['checked']['clean'])
        self.reply['lint']['issues'] = []
        self.reply['contact']['errors'] = {'s2_clip': {'message': 'cannot draw'}}
        text = self.run_cmd('check')
        self.assertIn('cannot draw', text)
        self.assertIn('s2_clip', text)
        self.assertFalse(json.loads(self.project.read_text())['checked']['clean'])

    def test_reuse_archived_project(self):
        self.prepared()
        self.run_cmd('build')
        self.run_cmd('create')
        self.edit['captions'][0]['text'] = 'Another picture'
        self.run_cmd('build')
        self.reply['create']['project'] = 'file:22222222-2222-3333-4444-555555555555'
        self.run_cmd('create')
        self.edit['captions'][0]['text'] = 'One word'
        self.run_cmd('build')
        self.assertIn('check', self.run_cmd('create', good=False))
        self.assertEqual(len(self.calls()), 2)
        self.run_cmd('check')
        self.assertEqual(self.calls()[-2], ['motion', 'lint', 'krea', PROJECT])

    def test_bad_record(self):
        self.checked()
        self.rec(exports=[None])
        text = self.export_cmd(good=False)
        self.assertIn('record', text)
        self.assertEqual(self.calls(), [])
        self.rec(exports=[dict(outcome='sent', project=PROJECT, id='job', size='720p', before=20,
                               after=20, difference=0, picture='../../one.mp4', picture_sha256=self.digest('one.mp4'))])
        self.assertIn('record', self.run_cmd('collect', good=False))
        self.assertFalse((self.root / 'post/cut.mp4').exists())

    def test_contact_count_bounds(self):
        self.project_fixture()
        for count, scenes in [(4, 1), (24, 15)]:
            self.edit.update(video=[{'card': 'card.png', 'seconds': 2}] * scenes, overlays=[], captions=[])
            self.run_cmd('build')
            self.rec(sha256=hashlib.sha256(self.doc.read_bytes()).hexdigest())
            self.run_cmd('check')
            self.assertEqual(self.calls()[-1][5], str(count))

    def test_legacy_revision_zero_only(self):
        self.project_fixture()
        original = json.loads(self.project.read_text())
        del original['created_revision']
        for revision, accepted in [(0,True), (1,False), (False,False)]:
            with self.subTest(revision=revision):
                self.reply['lint']['revision'] = self.reply['contact']['revision'] = int(revision)
                self.project.write_text(json.dumps({**original, 'revision': revision}))
                text = self.run_cmd('check', good=accepted)
                self.assertIn('Look at' if accepted else 'edit.json', text)

    def test_hand_edited_doc(self):
        self.checked()
        self.run_cmd('build')
        self.rec(sha256=hashlib.sha256(self.doc.read_bytes()).hexdigest())
        doc=json.loads(self.doc.read_text())
        doc['layers']['s1_clip']['props']['volume']=1
        self.doc.write_text(json.dumps(doc))
        for command in ('create','check','export'):
            with self.subTest(command=command):
                text=self.export_cmd(good=False) if command=='export' else self.run_cmd(command,good=False)
                self.assertIn('Run build',text)
        self.assertEqual(self.calls(),[])

    def test_last_lint_warning(self):
        self.checked()
        self.run_cmd('check')
        self.reply['lint']['issues']=[dict(severity='warn',message='new warning')]
        self.assertIn('lint',self.export_cmd(good=False))
        self.assertNotIn(['motion','export'],[c[:2] for c in self.calls()])

    def test_lint_wrong_project(self):
        self.checked()
        self.reply['lint']['project']='file:22222222-2222-3333-4444-555555555555'
        self.assertIn('lint',self.run_cmd('check',good=False))
        self.assertEqual(self.calls(),[['motion','lint','krea',PROJECT]])

    def test_cut_boundaries(self):
        self.prepared()
        spans=[(0.2,1.0),(1.0,1.4)]
        self.edit['captions']=[dict(start=a,end=b,text='Cut') for a,b in spans]
        self.edit['overlays']=[dict(start=a,end=b,image='tile.png',x=0,y=0) for a,b in spans]
        self.run_cmd('build')
        doc=json.loads(self.doc.read_text())
        layers=doc['layers']
        self.assertEqual([s['layers'] for s in doc['scenes']], [['s1_clip','s1_ov1','s1_cap1'],['s2_clip','s2_ov2','s2_cap2'],['s3_card']])
        for name,window in [('s1_cap1',(0.2,1)),('s1_ov1',(0.2,1)),('s2_cap2',(0,0.4)),('s2_ov2',(0,0.4))]:
            self.assertEqual((layers[name]['in'],layers[name]['out']),window)

    def test_refused_create_retries(self):
        self.prepared()
        self.reply.update(fail='create',code='KREA_REFUSED')
        self.assertIn('refused',self.run_cmd('create',good=False))
        self.assertFalse(self.project.exists())
        del self.reply['fail']
        self.run_cmd('create')
        self.assertEqual(len(self.calls()),2)

    def test_created_revision(self):
        self.checked()
        self.reply['lint']['revision'] = self.reply['contact']['revision'] = 2
        for command in ('check', 'export'):
            with self.subTest(command=command):
                self.rec(checked=dict(clean=True, revision=1))
                text = self.run_cmd('check', good=False) if command == 'check' else self.export_cmd(good=False)
                self.assertIn('edit.json', text)
                self.assertIn('create', text)
                self.assertEqual(json.loads(self.project.read_text())['revision'], 1)
                if command == 'check': self.assertNotIn('checked',json.loads(self.project.read_text()))
                self.assertFalse(any(c[:2] in (['motion','contact'], ['motion','export']) for c in self.calls()))
                self.assertEqual(list(self.folder.glob('*.jpg')), [])

    def test_check_changed_project(self):
        self.checked()
        self.reply['contact']['revision'] = 2
        self.assertIn('revision', self.run_cmd('check', good=False))
        n = len(self.calls())
        self.assertIn('check', self.export_cmd(good=False))
        self.assertEqual(len(self.calls()), n)
        self.rec(sha256='stale')
        self.assertIn('current document', self.export_cmd(good=False))
        self.assertEqual(len(self.calls()), n)

    def test_create(self):
        self.prepared()
        (self.root / 'film.json').write_text('{"code":"FIG","scenes":[]}')
        self.reply['traceClaim']='create'
        self.run_cmd('create')
        self.assertEqual(json.loads((self.base/'claim').read_text()).get('outcome'),'unknown')
        self.assertEqual(self.calls(), [['motion', 'create', 'krea', '--name', 'FIG cut',
            '--doc-file', str(self.doc)]])
        rec = json.loads(self.project.read_text())
        self.assertEqual((rec['project'], rec['url'], rec['revision'], rec['sha256']),
            (PROJECT, 'https://editor.krea.ai/test', 1, hashlib.sha256(self.doc.read_bytes()).hexdigest()))
        self.assertTrue(rec['at'])
        self.assertEqual(rec['created_revision'], 1)
        self.assertIn('check', self.run_cmd('create', good=False))
        self.assertEqual(len(self.calls()), 1)
        self.edit['captions'][0]['text'] = 'Changed'
        self.run_cmd('build')
        self.run_cmd('create')
        self.assertEqual(len(json.loads(self.project.read_text())['history']), 1)
        self.assertEqual(json.loads(self.project.read_text())['history'][0]['sha256'], rec['sha256'])

    def test_unknown_create(self):
        self.prepared()
        self.reply.update(fail='create', code='')
        self.assertIn('Krea Drive', self.run_cmd('create', good=False))
        del self.reply['fail']
        self.assertEqual(json.loads(self.project.read_text())['outcome'], 'unknown')
        self.assertIn('--again', self.run_cmd('create', good=False))
        self.assertEqual(len(self.calls()), 1)
        self.run_cmd('create', '--again')
        self.assertEqual(len(self.calls()), 2)
        self.assertIn('film cut', self.calls()[1])

    def test_unknown_archived_create(self):
        self.prepared()
        self.run_cmd('build')
        self.reply.update(fail='create', code='uncertain')
        self.assertIn('Krea Drive', self.run_cmd('create', good=False))
        del self.reply['fail']
        self.edit['captions'][0]['text'] = 'Another cut'
        self.run_cmd('build')
        self.run_cmd('create', '--again')
        self.edit['captions'][0]['text'] = 'One word'
        self.run_cmd('build')
        self.assertIn('--again', self.run_cmd('create', good=False))
        self.assertEqual(len(self.calls()), 2)

    def test_old_gateway_create(self):
        self.prepared()
        self.js.write_text(STUB.replace('video motion create krea', 'unsupported'))
        self.assertIn('assemble.py render', self.run_cmd('create', good=False))
        self.assertEqual(self.calls(), [])

    def test_upload_address(self):
        self.prepared()
        cache=self.folder/'uploads.json'
        known=json.loads(cache.read_text())
        before=self.doc.read_bytes()
        for url in ('http://assets.krea.ai/x', 'https://krea.ai.evil.invalid/x', 'https://assets.krea.ai:443/x',
                    'https://user@assets.krea.ai/x', 'https://assets.krea.ai/x#frag', 'https://assets.krea.ai\\@evil.invalid/x'):
            with self.subTest(url=url):
                known['one.mp4']['url']=url
                cache.write_text(json.dumps(known))
                self.assertIn('address',self.run_cmd('build',good=False))
                self.assertEqual(self.doc.read_bytes(),before)
        self.assertEqual(self.calls(),[])

    def test_timeline_frames(self):
        self.prepared()
        for fps, seconds, frames in [(25,1.02,[26,25,25]), (24,4.99,[120,120,119,120,120,120,119])]:
            with self.subTest(fps=fps):
                self.edit.update(fps=fps, video=[dict(card='card.png',seconds=seconds)]*len(frames),
                                 captions=[dict(start=0.11,end=seconds+0.07,text='Two scenes')],
                                 overlays=[dict(image='tile.png',x=0,y=0,start=0.11,end=seconds+0.07,fade_in=0.13,fade_out=0.13)])
                text=self.run_cmd('build')
                doc=json.loads(self.doc.read_text())
                self.assertIn(f's1: 0 to {frames[0]/fps:g} s', text)
                durations=[s['duration'] for s in doc['scenes']]
                self.assertEqual(durations, [n/fps for n in frames])
                self.assertAlmostEqual(sum(durations)*fps, round(seconds*len(frames)*fps))
                for scene in doc['scenes']:
                    for ident in scene['layers'][1:]:
                        layer=doc['layers'][ident]
                        times=[layer['in'],layer['out']]+[k['t'] for k in layer.get('anim',{}).get('opacity',[])]
                        for t in times:
                            self.assertAlmostEqual(t*fps,round(t*fps))
                            self.assertTrue(0 <= t <= scene['duration'])

    def test_overlapping_fades(self):
        self.prepared()
        self.edit['overlays'][1].update(fade_in=0.4, fade_out=0.3)
        text = self.run_cmd('build', good=False)
        for expected in ('tile.png', '0.6', '0.3', '0.2'):
            self.assertIn(expected, text)

    def test_fades_straddling_cut(self):
        self.prepared()
        base = dict(image='tile.png', x=0, y=0, start=0.8, end=1.2)
        self.edit['overlays'] = [dict(base, fade_in=0.4), dict(base, fade_out=0.4)]
        self.run_cmd('build')
        layers = json.loads(self.doc.read_text())['layers']
        # Film time 1.0 is halfway through each fade. Do not restart either fade there.
        midpoint = (1.0 - 0.8) / 0.4
        for num, first, last in [(1, 0, 1), (2, 1, 0)]:
            at_cut = round(first + midpoint * (last - first), 9)
            before = layers[f's1_ov{num}']['anim']['opacity']
            after = layers[f's2_ov{num}']['anim']['opacity']
            self.assertEqual([(k['t'], k['v']) for k in before], [(0.8, first), (1.0, at_cut)])
            self.assertEqual([(k['t'], k['v']) for k in after], [(0.0, at_cut), (0.2, last)])
        self.assertEqual(self.calls(), [])

    def test_caption_arrivals(self):
        self.prepared()
        self.edit.update(fps=30, video=[dict(card='card.png', seconds=3)] * 2, overlays=[],
            captions=[dict(start=1.9, end=2.3, text='Late'), dict(start=2.8, end=3.2, text='Across'),
                      dict(start=0, end=0.5, text='First')])
        self.run_cmd('build')
        layers = json.loads(self.doc.read_text())['layers']
        rows = [(key, layer['in'], layer['out'], layer.get('textAnim'))
                for key, layer in layers.items() if layer['type'] == 'text']
        arrival = dict(unit='word', stagger=0.12, duration=0.28, start=0,
                       **{'from': dict(opacity=0, y=8, blur=8)})
        self.assertEqual(rows, [('s1_cap1', 1.9, 2.3, arrival), ('s1_cap2', 2.8, 3, arrival),
                                ('s1_cap3', 0, 0.5, arrival), ('s2_cap2', 0, 0.2, None)])

    def test_build(self):
        self.assertIn('upload', self.run_cmd('build', good=False))
        self.run_cmd('upload')
        before = self.calls()
        text = self.run_cmd('build')
        path = self.folder / 'doc.json'
        raw = path.read_bytes()
        self.assertEqual(json.loads(raw), self.document())
        self.assertIn(hashlib.sha256(raw).hexdigest(), text)
        self.assertIn('1 to 1.6', text)
        self.assertIn('3 layers', text)
        self.run_cmd('build')
        self.assertEqual(raw, path.read_bytes())
        shutil.copyfile(self.root / 'two.mp4', self.root / 'one.mp4')
        self.assertIn('upload', self.run_cmd('build', good=False))
        self.assertEqual(before, self.calls())

    def test_upload(self):
        names = ['one.mp4', 'two.mp4', 'card.png', 'tile.png']
        self.run_cmd('upload')
        self.run_cmd('upload')
        self.assertEqual(self.calls(), [['upload', 'krea', str(self.root / n), '--sha256',
            self.digest(n)] for n in names])
        shutil.copyfile(self.root / 'two.mp4', self.root / 'one.mp4')
        self.run_cmd('upload')
        self.assertEqual(self.calls()[4:], [['upload', 'krea', str(self.root / 'one.mp4'),
            '--sha256', self.digest('one.mp4')]])
        self.edit['audio']['clips'] = -1
        self.assertIn('audio', self.run_cmd('upload', good=False))
        self.assertEqual(len(self.calls()), 5)
if __name__ == '__main__':
    unittest.main()
