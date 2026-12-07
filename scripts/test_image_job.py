"""Offline CLI contract tests for still image jobs; only DSHProxy and HTTPS are stand-ins."""
import hashlib
import json
from pathlib import Path
import unittest

from test_scene_pipeline import Fixture, script


STUB = r'''
// video upload krea; video image quote seedream-5.5 krea
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '../..');
exports.run = async (args, emit) => {
 fs.appendFileSync(path.join(root, 'calls.jsonl'), JSON.stringify(args)+'\n');
 const mode = fs.readFileSync(path.join(root,'mode.txt'),'utf8');
 function fail(code) { throw Object.assign(new Error('refused'), {code}); }
 let data;
 if (args[0]==='upload') data={assetUrl:mode.startsWith('url:') ? mode.slice(4) : 'https://assets.krea.ai/X%2fy?name='+path.basename(args[2])};
 else if (args[0]==='status') data={id:args[3],status:'completed',outputUrl:mode==='http'?'http://example.invalid/a':'https://example.invalid/a'};
 else if (mode==='old') fail('KREA_BAD_REQUEST');
 else if (args[1]==='quote') data={compute_units:14.811,is_estimated:false,available_compute_units:60,affordable:mode!=='poor'};
 else if (args[1]==='submit') {
   if (mode==='hold') {
     fs.writeFileSync(path.join(root,'entered'),'');
     const deadline=Date.now()+20000;
     while (!fs.existsSync(path.join(root,'release'))) {
       if (Date.now()>deadline) fail('stub timeout');
       await new Promise(resolve=>setTimeout(resolve,20));
     }
   }
   if (mode==='slow') await new Promise(resolve=>setTimeout(resolve,300));
   if (mode==='unknown') fail('KREA_UNCERTAIN');
   if (mode==='no-code') throw new Error('no reply');
   if (mode==='no-id') return emit(JSON.stringify({status:'scheduled'}));
   if (mode==='refused') fail('VIDEO_OVER_CAP');
   data={id:'image-1',status:'scheduled'};
 } else fail('unexpected');
 emit(JSON.stringify(data));
};
'''


class ImageTest(Fixture):
    def setUp(self):
        super().setUp()
        self.base = Path(self.root)
        self.write('proxy/src/video/command.js', STUB)
        self.write('proxy/mode.txt', 'ok')
        self.write('cast/mara_2.jpg', 'y')
        self.save()
        self.sheet = 'short red hair; a scar through the left eyebrow.'
        self.plate = 'NO PEOPLE. Two pale walls.'
        for kind, name, text in [('sheets','mara',self.sheet), ('plates','kitchen',self.plate)]:
            (self.base/'prompts'/kind).mkdir()
            self.write(f'prompts/{kind}/{name}.txt', text)

    def args(self, command, *args, sheet=False):
        return [command,'--film',self.film,'--dshproxy',self.proxy,
                *(['--sheet','mara'] if sheet else ['--plate','kitchen']), *args]

    def invoke(self, command, *args, sheet=False, reject=None):
        code, out = script('image_job.py', *self.args(command,*args,sheet=sheet))
        self.assertNotIn('Traceback', out)
        self.assertEqual(code, int(reject is not None), out)
        if reject is not None:
            self.assertIn(reject, out)
        return out

    def test_sheet_upload_hashes(self):
        self.invoke('upload', sheet=True)
        self.invoke('upload', sheet=True)
        self.assertEqual(self.calls(), [['upload','krea',str(self.base/'cast'/f'mara_{n}.jpg'),'--sha256',hashlib.sha256(raw).hexdigest()] for n,raw in ((1,b'x'),(2,b'y'))])

    def test_gates_keep_images_local(self):
        for sheet, gate in ((True,'casting'), (False,'creative')):
            self.manifest['approvals'][gate] = ''
            self.save()
            for command in ('upload','quote','submit'):
                self.invoke(command,*(['--take','1'] if command=='submit' else []), sheet=sheet,reject=gate)
        self.assertEqual(self.calls(), [])

    def test_prompt_refusals(self):
        for sheet,path,bad,why in ((True,'sheets/mara','short red hair','identifying detail'),
                (False,'plates/kitchen','nobody here','no people'),(False,'plates/kitchen',' \n','empty'),
                (False,'plates/kitchen','NO PEOPLE'+'é'*8000,'16,000'),(False,'plates/kitchen',None,'missing')):
            target = self.base/'prompts'/(path+'.txt')
            if bad is None: target.unlink()
            else: target.write_text(bad, encoding='utf8')
            self.invoke('quote', sheet=sheet, reject=why)
        self.assertEqual(self.calls(), [])

    def test_upload_rejects_non_krea_addresses(self):
        for url in ('https://A.krea.ai/u','https://a.krea.ai/A/../u','https://krea.ai/u',
                    'https://a.krea.ai','https://a..krea.ai/u','http://a.krea.ai/u','https://krea.ai.example/u','https://a.krea.ai:443/u',
                    'https://x@a.krea.ai/u','https://a.krea.ai/u#','https://a.krea.ai/u#frag',
                    'https://evil.invalid\\@a.krea.ai/u', ' https://a.krea.ai/u'):
            self.write('proxy/mode.txt','url:'+url)
            self.invoke('upload',sheet=True,reject='address')
        self.assertFalse((self.base/'runs/uploads.json').exists())

    def options(self, sheet, style, seed):
        opts = ['--width','3072','--height','1024'] if sheet else ['--width','1920','--height','1080']
        for fname, strength in style:
            opts += ['--style-image','https://assets.krea.ai/X%2fy?name='+fname,'--strength',strength]
        return opts + ['--seed',str(seed),'--prompt',self.sheet if sheet else self.plate]

    def test_sheet_and_plate_quote_arguments(self):
        for sheet, styles in ((True,[('mara_1.jpg','0.8'),('mara_2.jpg','0.8')]),
                              (False,[]),(False,[('mara_1.jpg','0.63')])):
            if not sheet and styles:
                self.raw(lambda data:data['locations'][0].update(plate_style={'image':'cast/mara_1.jpg','strength':.63}))
                self.approve_creative()
            self.invoke('upload',sheet=sheet)
            self.invoke('quote',sheet=sheet)
            self.assertEqual(self.calls()[-1],['image','quote','seedream-5.5','krea',*self.options(sheet,styles,1001)])

    def test_changed_photo_needs_new_upload(self):
        self.invoke('upload',sheet=True)
        self.write('cast/mara_1.jpg','changed')
        self.save()
        self.invoke('quote',sheet=True,reject='upload')
        self.assertEqual(len(self.calls()),2)
        self.invoke('upload',sheet=True)
        self.invoke('quote',sheet=True)
        self.assertEqual(len(self.calls('upload')),3)

    def test_seed_override_and_limits(self):
        for value in ('0','2147483647'):
            self.invoke('quote','--seed',value)
            self.assertEqual(self.calls()[-1][-4:],['--seed',value,'--prompt',self.plate])
        for value in ('-1','2147483648'):
            self.invoke('quote','--seed',value,reject='seed')
        self.assertEqual(len(self.calls()),2)

    def test_old_proxy_explains_manual_route(self):
        self.write('proxy/mode.txt','old')
        out = self.invoke('quote',reject='cannot generate images')
        self.assertIn('Nothing was sent',out)
        self.assertIn('by hand',out)

    def takefile(self, name, sheet=False):
        return self.base/'runs'/('_sheets/mara' if sheet else '_plates/kitchen')/'take1'/name

    def approve(self, sheet=False):
        self.invoke('approve','--take','1','--by','owner today: yes',sheet=sheet)

    def test_requote_withdraws_approval(self):
        self.invoke('quote')
        self.approve()
        approval = json.loads(self.takefile('approval.json').read_text())
        self.assertEqual((approval['take'],approval['units'],approval['by']), (1,14.811,'owner today: yes'))
        self.invoke('quote')
        self.assertFalse(self.takefile('approval.json').exists())
        self.assertFalse((self.takefile('quote.json').parents[1]/'take2').exists())

    def test_reject_edited_request_and_prompt(self):
        self.invoke('upload',sheet=True)
        self.invoke('quote',sheet=True)
        path = self.takefile('quote.json',True)
        for field,value in [('width',1024),('height',512),('seed',7),('strength',.75),('url','https://other.krea.ai/x'),('sha256','0'*64)]:
            record = json.loads(path.read_text())
            original = path.read_bytes()
            target = record['request']['styles'][0] if field in ('strength','url','sha256') else record['request']
            target[field] = value
            path.write_text(json.dumps(record))
            self.invoke('approve','--take','1','--by','owner: yes',sheet=True,reject='changed')
            path.write_bytes(original)
        self.write('prompts/sheets/mara.txt',self.sheet+' Again.')
        self.invoke('approve','--take','1','--by','owner: yes',sheet=True,reject='changed')
        self.assertFalse(self.takefile('approval.json',True).exists())

    def test_no_approval_for_unaffordable_or_blank(self):
        self.write('proxy/mode.txt','poor')
        self.invoke('quote')
        self.invoke('approve','--take','1','--by','owner: yes',reject='balance')
        self.write('proxy/mode.txt','ok')
        self.invoke('quote')
        self.invoke('approve','--take','1','--by',' ',reject='words')
        self.assertFalse(self.takefile('approval.json').exists())

    def test_exact_send_and_next_take_seed(self):
        for sheet, styles in ((False,[]),(True,[('mara_1.jpg','0.8'),('mara_2.jpg','0.8')])):
            self.invoke('upload',sheet=sheet)
            self.invoke('quote',sheet=sheet)
            self.approve(sheet)
            self.invoke('submit','--take','1',sheet=sheet)
            self.assertEqual(self.calls()[-1],['image','submit','seedream-5.5','krea','--max-units','14.82','--confirm-charge',*self.options(sheet,styles,1001)])
            count = len(self.calls())
            self.invoke('submit','--take','1',sheet=sheet,reject='closed')
            self.assertEqual(len(self.calls()),count)
            self.invoke('quote',sheet=sheet)
            self.assertEqual(self.calls()[-1][-4:-2],['--seed','1002'])
        self.raw(lambda data:data['locations'][0].update(plate_style={'image':'cast/mara_1.jpg','strength':.55}))
        self.approve_creative()
        self.invoke('quote','--seed','0')
        self.invoke('approve','--take','2','--by','owner: yes')
        self.invoke('submit','--take','2')
        self.assertEqual(self.calls()[-1],['image','submit','seedream-5.5','krea','--max-units','14.82','--confirm-charge',*self.options(False,[('mara_1.jpg','0.55')],0)])

    def test_approval_binding_and_missing_approval(self):
        self.invoke('quote')
        self.invoke('submit','--take','1',reject='approval')
        self.approve()
        path = self.takefile('approval.json')
        original = json.loads(path.read_text())
        for key,value in [('take',2),('quote_at','other'),('units',1),('fingerprint','other'),('by',' ')]:
            path.write_text(json.dumps({**original,key:value}))
            self.invoke('submit','--take','1',reject='approval')
        self.assertEqual(len(self.calls()),1)

    def test_send_known_refusal_then_unknown(self):
        self.invoke('quote')
        self.approve()
        for mode, words in [('refused','VIDEO_OVER_CAP'),('old','DSHProxy did not accept the image request. Nothing was sent. Quote again.'),('unknown','OUTCOME UNKNOWN')]:
            self.write('proxy/mode.txt',mode)
            self.invoke('submit','--take','1',reject=words)
        self.write('proxy/mode.txt','ok')
        self.invoke('submit','--take','1',reject='closed')
        self.assertEqual(len(self.calls()),4)

    def test_simultaneous_submit_sends_once(self):
        from concurrent.futures import ThreadPoolExecutor
        self.invoke('quote')
        self.approve()
        self.write('proxy/mode.txt','slow')
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: script('image_job.py',*self.args('submit','--take','1')),range(2)))
        self.assertEqual(sorted(code for code,_ in results),[0,1],results)
        self.assertEqual(len(self.calls()),2)

    def test_submit_held_in_stub_excludes_second_process(self):
        import time
        from concurrent.futures import ThreadPoolExecutor
        self.invoke('quote')
        self.approve()
        self.write('proxy/mode.txt','hold')
        proxy = Path(self.proxy)
        with ThreadPoolExecutor(1) as pool:
            first = pool.submit(self.invoke,'submit','--take','1')
            try:
                deadline = time.monotonic()+15
                while not (proxy/'entered').exists() and time.monotonic()<deadline:
                    time.sleep(.02)
                self.assertTrue((proxy/'entered').exists(),'first submit did not reach stub')
                self.invoke('submit','--take','1',reject='in progress')
                self.assertFalse(first.done())
                self.assertEqual(len([c for c in self.calls() if c[:2]==['image','submit']]),1)
            finally:
                (proxy/'release').touch()
            self.assertIn('Sent once',first.result())

    def test_submit_claim_is_exclusive_independently_of_lock(self):
        import image_job
        self.invoke('quote')
        self.approve()
        folder = self.takefile('quote.json').parent
        quote = json.loads((folder/'quote.json').read_text())
        claim = folder/'submit_started.json'
        claim.write_bytes(b'prior send')
        with self.assertRaises(FileExistsError):
            image_job.submit(folder,self.proxy,quote,quote['request'],1)
        self.assertEqual(claim.read_bytes(),b'prior send')
        self.assertEqual(len(self.calls()),1)

    def test_quote_and_approval_show_size_seed_and_units(self):
        for sheet,size in ((False,'1920x1080'),(True,'3072x1024')):
            self.invoke('upload',sheet=sheet)
            quote = self.invoke('quote','--seed','907',sheet=sheet)
            approval = self.invoke('approve','--take','1','--by','owner: yes',sheet=sheet)
            for output in (quote,approval):
                self.assertIn(size,output)
                self.assertIn('seed 907',output)
                self.assertIn('14.811 units',output)

    def collect(self, sheet, response):
        import contextlib
        import io
        from unittest.mock import patch
        import image_job
        output = io.StringIO()
        with patch('urllib.request.OpenerDirector.open', return_value=io.BytesIO(response)) as network, contextlib.redirect_stdout(output):
            code = image_job.main(self.args('collect','--take','1',sheet=sheet))
        return code, output.getvalue(), network.call_count

    def test_collect_both_kinds_without_overwrite(self):
        from test_scene_pipeline import image
        src = self.base/'small.png'
        image(str(src),'64x48')
        for sheet in (True,False):
            self.invoke('upload',sheet=sheet)
            self.invoke('quote',sheet=sheet)
            self.approve(sheet)
            self.invoke('submit','--take','1',sheet=sheet)
            manifest = Path(self.film).read_bytes()
            code,out,calls = self.collect(sheet,src.read_bytes())
            self.assertEqual((code,calls),(0,1),out)
            for word in ('64x48','3072x1024' if sheet else '1920x1080','sheet_padded' if sheet else 'lighting','gate'):
                self.assertIn(word,out)
            target = self.base/('sheets/mara_take1.png' if sheet else 'plates/kitchen_take1.png')
            self.assertEqual(target.read_bytes(),src.read_bytes())
            self.assertEqual(self.collect(sheet,b'other')[2],0)
            self.assertEqual(target.read_bytes(),src.read_bytes())
            self.assertEqual(self.calls()[-1],['status','seedream-5.5','krea','image-1'])
            self.assertEqual(json.loads(self.takefile('status.json',sheet).read_text())['status'],'completed')
            self.assertEqual(Path(self.film).read_bytes(),manifest)

    def rejected_body_then_retry(self, body, why, limit=64*1024*1024):
        from unittest.mock import patch
        from test_scene_pipeline import image
        self.invoke('quote')
        self.approve()
        self.invoke('submit','--take','1')
        before = set((self.base/'plates').iterdir())
        with patch('image_job.MAX_IMAGE_BYTES',limit,create=True):
            code,out,calls = self.collect(False,body)
        self.assertEqual(set((self.base/'plates').iterdir()),before,'invalid or temporary file left in plates')
        self.assertEqual((code,calls),(1,1),out)
        self.assertIn(why,out)
        self.assertIn('collect again',out)
        status = json.loads(self.takefile('status.json').read_text())
        self.assertNotIn('image',status)
        src = self.base/'valid.png'
        image(str(src),'64x48')
        code,out,calls = self.collect(False,src.read_bytes())
        self.assertEqual((code,calls),(0,1),out)
        self.assertEqual((self.base/'plates/kitchen_take1.png').read_bytes(),src.read_bytes())

    def test_html_is_not_published(self):
        self.rejected_body_then_retry(b'<html>not an image</html>','signature')

    def test_empty_body_is_not_published(self):
        self.rejected_body_then_retry(b'','empty')

    def test_oversize_body_is_not_published(self):
        self.rejected_body_then_retry(b'\x89PNG\r\n\x1a\n'+bytes(25),'byte limit',limit=32)

    def test_unmeasurable_picture_is_not_published(self):
        self.rejected_body_then_retry(b'\x89PNG\r\n\x1a\nnot an image','ffprobe')

    def test_collect_http_is_never_fetched(self):
        self.invoke('quote')
        self.approve()
        self.invoke('submit','--take','1')
        self.write('proxy/mode.txt','http')
        code,out,calls = self.collect(False,b'')
        self.assertEqual((code,calls),(1,0),out)
        self.assertIn('https',out)
        self.assertFalse((self.base/'plates/kitchen_take1.png').exists())

    def test_proxy_without_image_help_never_called(self):
        self.invoke('quote')
        self.approve()
        self.write('proxy/src/video/command.js', STUB.replace('video image quote seedream-5.5 krea',''))
        for command,args in [('submit',['--take','1']),('quote',[])]:
            self.invoke(command,*args,reject='cannot generate images')
        self.assertEqual(len(self.calls()),1)

    def test_submit_checks_current_gate_and_uploaded_styles(self):
        self.invoke('upload',sheet=True)
        self.invoke('quote',sheet=True)
        self.approve(True)
        self.manifest['approvals']['casting'] = ''
        self.save()
        self.invoke('submit','--take','1',sheet=True,reject='casting')
        self.manifest['approvals']['casting'] = 'owner said yes'
        self.save()
        cache = self.base/'runs/uploads.json'
        entries = json.loads(cache.read_text())
        entries[hashlib.sha256(b'x').hexdigest()]['url'] = 'https://other.krea.ai/still'
        cache.write_text(json.dumps(entries))
        self.invoke('submit','--take','1',sheet=True,reject='changed')
        self.assertEqual(len(self.calls()),3)

    def test_broken_record_and_manifest_give_plain_refusal(self):
        self.invoke('quote')
        self.takefile('quote.json').write_text('[')
        self.invoke('submit','--take','1',reject='STOPPED')
        Path(self.film).write_text('[')
        self.invoke('quote',reject='STOPPED')
        self.assertEqual(len(self.calls()),1)

    def test_take_record_link_cannot_write_outside_film(self):
        # A parent directory may be replaced by a symlink/junction. Windows does not
        # require symlink privileges for a junction to a local test directory.
        import os
        import subprocess
        import tempfile
        self.invoke('quote')
        folder = self.takefile('quote.json').parent
        folder.rename(folder.with_name('original'))
        with tempfile.TemporaryDirectory() as external:
            if os.name == 'nt':
                subprocess.run(['cmd','/c','mklink','/J',str(folder),external],check=True,capture_output=True)
            else:
                folder.symlink_to(external, target_is_directory=True)
            try:
                self.invoke('quote',reject='film folder')
                self.assertEqual(list(Path(external).iterdir()),[])
            finally:
                if os.name == 'nt': folder.rmdir()
                else: folder.unlink()
        self.assertEqual(len(self.calls()),1)

    def test_unconfirmed_reply_records_unknown_and_closes(self):
        for number,mode in enumerate(('no-code','no-id'),1):
            args = ['--take',str(number)]
            self.write('proxy/mode.txt','ok')
            self.invoke('quote')
            self.invoke('approve',*args,'--by','owner: yes')
            self.write('proxy/mode.txt',mode)
            self.invoke('submit',*args,reject='OUTCOME UNKNOWN')
            self.invoke('submit',*args,reject='closed')
            claim = self.takefile('quote.json').parents[1]/f'take{number}'/'submit_started.json'
            self.assertEqual(json.loads(claim.read_text()).get('outcome'),'unknown')
        self.assertEqual(len([c for c in self.calls() if c[:2]==['image','submit']]),2)

    def approve_creative(self):
        code, out = script('film.py','approve',self.film,'creative','--by','owner today: use this style')
        self.assertEqual(code,0,out)

    def test_creative_approval_covers_optional_style_and_bytes(self):
        # Fingerprint captured from this no-style fixture on 33a5ed2.
        self.raw(lambda d: d['approvals']['creative'].update(files='fbdf186ed1fa9ddde1a7eecc989f84ede17d37f20621d8ac9246b9ff1bb7af80'))
        self.assertEqual(self.status('--require','prompts')[0],0)
        self.write('cast/room.jpg','first')
        self.write('cast/other.jpg','first')
        for change in (lambda: self.raw(lambda d: d['locations'][0].update(plate_style={'image':'cast/room.jpg','strength':.5})),
                       lambda: self.raw(lambda d: d['locations'][0]['plate_style'].update(strength=.65)),
                       lambda: self.raw(lambda d: d['locations'][0]['plate_style'].update(image='cast/other.jpg')),
                       lambda: self.write('cast/other.jpg','different pixels')):
            change()
            for gate in ('creative','plates','prompts'):
                code,out = self.status('--require',gate)
                self.assertEqual(code,1,out)
                self.assertIn('changed after the approval',out)
            self.invoke('quote',reject='creative')
            self.approve_creative()
            self.assertEqual(self.status('--require','prompts')[0],0)
        self.assertEqual(self.calls(),[])

    def test_people_without_no_is_not_empty_plate(self):
        self.write('prompts/plates/kitchen.txt','People in the room.')
        self.invoke('quote',reject='no people')
        self.assertEqual(self.calls(),[])

    def test_moved_quote_for_same_prompt_other_subject_refused(self):
        import shutil
        self.manifest['locations'].append({**self.manifest['locations'][0],'id':'annex'})
        self.save()
        self.write('prompts/plates/annex.txt',self.plate)
        self.invoke('quote')
        old = self.takefile('quote.json').parent
        new = self.base/'runs/_plates/annex/take1'
        shutil.copytree(old,new)
        code,out = script('image_job.py','approve','--plate','annex','--film',self.film,
                          '--dshproxy',self.proxy,'--take','1','--by','owner: yes')
        self.assertEqual(code,1,out)
        self.assertIn('changed',out)
        self.assertFalse((new/'approval.json').exists())

    def test_http_redirect_is_not_followed(self):
        import io
        import urllib.request
        from email.message import Message
        from unittest.mock import patch
        import image_job
        headers = Message()
        headers['Location'] = 'http://example.invalid/insecure'
        redirect = urllib.response.addinfourl(io.BytesIO(),headers,'https://example.invalid/start',302)
        redirect.msg = 'Found'
        cleartext = urllib.response.addinfourl(io.BytesIO(),Message(),'http://example.invalid/insecure',200)
        cleartext.msg = 'OK'
        with patch.object(urllib.request.HTTPSHandler,'https_open',return_value=redirect), \
             patch.object(urllib.request.HTTPHandler,'http_open',return_value=cleartext) as insecure:
            with self.assertRaisesRegex(image_job.Stop,'https'):
                image_job.save_image('https://example.invalid/start', self.base/'no.png')
            insecure.assert_not_called()
        self.assertFalse((self.base/'no.png').exists())

    def test_old_quote_refused_at_approve_and_submit(self):
        self.invoke('quote')
        self.approve()
        for name,key in [('quote.json','at'),('approval.json','quote_at')]:
            path = self.takefile(name)
            record = json.loads(path.read_text())
            record[key] = '2000-01-01T00:00:00+00:00'
            path.write_text(json.dumps(record))
        self.invoke('approve','--take','1','--by','owner: yes',reject='expired')
        self.invoke('submit','--take','1',reject='expired')
        self.assertEqual(len(self.calls()),1)

    def test_cached_upload_non_krea_address_rejected(self):
        self.invoke('upload',sheet=True)
        path = self.base/'runs/uploads.json'
        record = json.loads(path.read_text())
        record[hashlib.sha256(b'x').hexdigest()]['url'] = 'https://other.invalid/style'
        path.write_text(json.dumps(record))
        self.invoke('quote',sheet=True,reject='address')
        self.assertEqual(len(self.calls()),2)

    def test_publish_collision_keeps_existing_picture(self):
        import io
        from unittest.mock import patch
        import image_job
        from test_scene_pipeline import image
        source = self.base/'download.png'
        image(str(source),'64x48')
        original = (self.base/'plates/kitchen.png').read_bytes()
        target = self.base/'collision.png'
        def download(*args, **kwargs):
            target.write_bytes(original)  # Another creator after the existence check.
            return io.BytesIO(source.read_bytes())
        with patch('urllib.request.OpenerDirector.open',side_effect=download):
            self.assertEqual(image_job.save_image('https://example.invalid/a',target),(1920,1080))
        self.assertEqual(target.read_bytes(),original)

    def test_bad_plate_style_blocks_creative(self):
        for style in ([], {'image': 1, 'strength': .5}, {'image': '../outside', 'strength': .5},
                      {'image': 'cast/mara_1.jpg', 'strength': True},
                      *({'image': 'cast/mara_1.jpg', 'strength': s} for s in (.29, 1.01, .333, '0.5'))):
            with self.subTest(style=style):
                self.raw(lambda data: data['locations'][0].update(plate_style=style))
                code, out = self.status('--require', 'creative')
                self.assertEqual(code, 1, out)
                self.assertIn('plate_style', out)


if __name__ == '__main__':
    unittest.main()
