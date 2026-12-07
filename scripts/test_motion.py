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
exports.run=async (args,print)=>{
 fs.appendFileSync(path.join(base,'calls'),JSON.stringify(args)+'\n');
 const op=args[0]==='motion'?args[1]:args[0], cfg=JSON.parse(fs.readFileSync(path.join(base,'reply')));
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
        ff('-f', 'lavfi', '-i', 'color=red:s=320x180:r=25:d=2', cls.assets / 'two.mp4')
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
        for id, s, a, b, x, y, keys in [('s1_ov1', 's1', 0.1, 0.8, 30, 15, []), ('s1_ov2',
            's1', 0.8, 1, 60, 20, [(0.8, 0), (0.9, 1)]), ('s2_ov2', 's2', 0, 0.4, 60, 20, [(0.3,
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
                    'start': a, 'from': {'opacity': 0, 'y': 8, 'blur': 8}}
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
        self.project.write_text(json.dumps(dict(project=PROJECT, revision=1, outcome='created',
            sha256=hashlib.sha256(self.doc.read_bytes()).hexdigest(), history=[])))

    def checked(self):
        self.project_fixture()
        self.rec(checked=dict(revision=1, clean=True))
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

    def test_export(self):
        self.checked()
        self.reply['lint']['revision'] = 2
        self.assertIn('check again', self.export_cmd(good=False))
        self.assertNotIn('export', [c[1] for c in self.calls()])
        self.reply['lint']['revision'] = 1
        text = self.export_cmd()
        self.assertIn('cannot be quoted', text)
        self.assertIn('balance', text)
        self.assertIn('revision', text)
        self.assertEqual(self.calls()[-3:], [['balance', 'krea'], ['motion', 'lint',
            'krea', PROJECT], ['motion', 'export', 'krea', PROJECT, '--size', '720p', '--confirm-charge']])
        rec = json.loads(self.project.read_text())['exports'][0]
        self.assertEqual((rec['id'], rec['revision'], rec['before'], rec['by']),
            ('job-1', 1, 20, 'Editor now approves this export'))
        n = len(self.calls())
        self.assertIn('--another', self.export_cmd(good=False))
        self.assertIn('new words', self.export_cmd('--another', good=False))
        self.assertEqual(len(self.calls()), n)
        self.export_cmd('--another', by='Please send one more export')
        self.assertEqual(len(json.loads(self.project.read_text())['exports']), 2)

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
        self.export_cmd()
        self.reply['balance']['compute_units']['total'] = 995.125
        self.run_cmd('collect')
        report = json.loads((self.folder / 'picture_1.measures.json').read_text())
        self.assertEqual(report['difference'], 4)
        self.assertTrue(report['has_sound'])
        self.assertEqual((self.folder / 'picture_2.mp4').read_bytes(), (self.root / 'two.mp4').read_bytes())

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
        self.assertIn('two frames', self.run_cmd('collect', good=False))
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
        framehash = lambda p: ff('-i', p, '-map', '0:v:0', '-f', 'framemd5', '-')
        self.assertEqual(framehash(path), framehash(self.root / 'two.mp4'))
        log = subprocess.run(['ffmpeg', '-i', path, '-vn', '-af', 'ebur128=peak=true',
            '-f', 'null', '-'], capture_output=True, text=True, timeout=30).stderr
        self.assertAlmostEqual(float(re.findall('I:\\s+(-?[\\d.]+) LUFS', log)[-1]), -14, delta=0.5)
        self.assertLessEqual(float(re.findall('Peak:\\s+(-?[\\d.]+) dBFS', log)[-1]), -1.5)
        before = path.read_bytes()
        self.assertIn('exists', self.run_cmd('collect', good=False))
        self.assertEqual(before, path.read_bytes())
        self.assertEqual(len(list(self.folder.glob('picture*.mp4'))), 1)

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

    def test_check(self):
        self.project_fixture()
        self.reply['lint']['issues'] = [dict(kind='type', severity='info', message='small')]
        self.reply['contact']['errors'] = {}
        self.run_cmd('check')
        first = self.folder / 'contact_rev1_1.jpg'
        self.assertEqual(self.calls(), [['motion', 'lint', 'krea', PROJECT], ['motion',
            'contact', 'krea', PROJECT, '--count', '6', '--output', str(first)]])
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
        self.run_cmd('create')
        self.assertEqual(self.calls(), [['motion', 'create', 'krea', '--name', 'FIG cut',
            '--doc-file', str(self.doc)]])
        rec = json.loads(self.project.read_text())
        self.assertEqual((rec['project'], rec['url'], rec['revision'], rec['sha256']),
            (PROJECT, 'https://editor.krea.ai/test', 1, hashlib.sha256(self.doc.read_bytes()).hexdigest()))
        self.assertTrue(rec['at'])
        self.assertIn('check', self.run_cmd('create', good=False))
        self.assertEqual(len(self.calls()), 1)
        self.edit['captions'][0]['text'] = 'Changed'
        self.run_cmd('build')
        self.run_cmd('create')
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
