"""Build the film's picture in Motion. Keep the sound mix local."""
import argparse
import json
import math
import os
from pathlib import Path
from http.client import HTTPException
import re
import sys
import tempfile

import assemble
import scene_job as jobs
from scene_job import Stop
from image_job import style_address


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        part = Path(tmp)/'record'
        part.write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf8', newline='\n')
        part.replace(path)


class FilmEdit(assemble.Edit):
    def record(self, name):
        folder = self.root/'post'/'motion'
        path = assemble.inside(self.root, 'post/motion/'+name, 'Motion records')
        if path.parent != folder or path != folder/name or Path(name).name != name:
            raise Stop('Check the record: Motion files must stay directly inside post/motion/.')
        return path

    def pictures(self):
        names = [row['source'] for row in self.rows]
        return dict.fromkeys(names + [o['image'] for o in self.data.get('overlays', [])])


def gateway(args):
    root = args.dshproxy or os.getenv('DSHPROXY_ROOT')
    if not root:
        raise Stop('Set DSHPROXY_ROOT or pass --dshproxy to find the gateway.')
    help_file = Path(root)/'src/video/command.js'
    help_text = help_file.read_text(encoding='utf8') if help_file.is_file() else ''
    if 'video motion create krea' not in help_text or (args.command == 'export' and 'video motion export krea' not in help_text):
        raise Stop('This DSHProxy cannot do this Motion step. Use assemble.py render to make the film locally.')
    return root


def call(root, command):
    reply = jobs.bridge(root, command)
    if not isinstance(reply, dict) or reply.get('ok') is not True or not isinstance(reply.get('data'), dict):
        raise Stop(f'The {command[0]} request failed. Check the gateway and the record.')
    return reply['data']


def assets(edit, root=None):
    cache = edit.record('uploads.json')
    known = assemble.load(cache) if cache.exists() else {}
    result = {}
    for name in edit.pictures():
        path = assemble.inside(edit.root, name, 'asset')
        digest = jobs.sha256_file(path)
        entry = known.get(name, {})
        if entry.get('sha256') != digest:
            if root is None:
                raise Stop(f'{name} has no current upload. Ask before running upload.')
            data = call(root, ['upload', 'krea', str(path), '--sha256', digest])
            known[name] = entry = {'sha256': digest, 'url': data['assetUrl']}
            result[name] = style_address(entry['url'])
            save(cache, known)
        else:
            result[name] = style_address(entry['url'])
    return result


def document(edit):
    urls = assets(edit)
    d = edit.data
    for overlay in d.get('overlays', []):
        span = overlay['end'] - overlay['start']
        up, down = overlay.get('fade_in', 0), overlay.get('fade_out', 0)
        if up + down > span + 1e-9:
            raise Stop(f"Overlapping fades on {overlay['image']} in a {span:g} s window. Shorten fade_in to at most {span-down:g} s or fade_out to at most {span-up:g} s.")
    w, h = d['width'], d['height']
    ids = {n: f'a{i}' for i, n in enumerate(urls, 1)}
    videos = {s['clip'] for s in d['video'] if 'clip' in s}
    doc = dict(width=w, height=h, fps=d['fps'], background='#000000', scenes=[], layers={}, assets={
        ids[n]: dict(id=ids[n], name=n, kind='video' if n in videos else 'image', url=url) for n,url in urls.items()})
    for i, (seg,row) in enumerate(zip(d['video'], edit.rows), 1):
        sid, name = f's{i}', row['source']
        start, end = row['start'], row['end']
        fps = d['fps']
        frame = lambda t: round(round(t, 9)*fps)
        first, last = frame(start), frame(end)
        if last == first: raise Stop(f'Scene {sid} has no frame. Lengthen it or increase fps.')
        local = lambda t: (min(last, max(first, frame(t))) - first)/fps
        scene = dict(id=sid, name=name, duration=local(end), background='#000000', layers=[])
        doc['scenes'].append(scene)

        def layer(label, kind, props, **fields):
            ident = sid+'_'+label
            scene['layers'].append(ident)
            result = dict(id=ident, type=kind, scene=sid, props=props, **fields)
            doc['layers'][ident] = result
            return result

        props = dict(asset=ids[name], x=w/2, y=h/2, w=w, h=h, fit='contain')
        if 'clip' in seg:
            props.update(startAt=seg['in'], volume=0)
            layer('clip', 'video', props)
        else:
            layer('card', 'image', props)
        for kind in ('overlays','captions'):
            for j,item in enumerate(d.get(kind, []), 1):
                a,b = item['start'],item['end']
                if frame(a) >= last or frame(b) <= first or frame(a) == frame(b):
                    continue
                window = {'in':local(max(a,start)), 'out':local(min(b,end))}
                if kind == 'captions':
                    props = dict(text=item['text'], font='Inter', weight=500, size=assemble.caption_size(h), color='#FFFFFF',
                                 x=w/2, y=round(h*0.83,9), align='center', maxWidth=w*0.9)
                    cap = layer(f'cap{j}', 'text', props, **window, effects=[dict(type='shadow', x=0, y=3, blur=16, color='rgba(0,0,0,0.6)')])
                    if frame(a) >= first:
                        cap['textAnim'] = {'unit':'word','stagger':0.12,'duration':0.28,'start':0,'from':{'opacity':0,'y':8,'blur':8}}
                else:
                    img = item['image']; vid = assemble.stream(edit.media[img],'video')
                    iw,ih = vid['width'],vid['height']
                    ov = layer(f'ov{j}', 'image', dict(asset=ids[img], x=item['x']+iw/2, y=item['y']+ih/2, w=iw, h=ih, fit='contain'), **window)
                    fades = []
                    for left,right,v0,v1 in [(a,a+item.get('fade_in',0),0,1),(b-item.get('fade_out',0),b,1,0)]:
                        lo,hi = max(start,left),min(end,right)
                        if hi <= lo: continue
                        value = lambda t: round(v0+(v1-v0)*(t-left)/(right-left),9)
                        fades.extend([dict(t=local(lo),v=value(lo),e='kreaOut'),dict(t=local(hi),v=value(hi))])
                    if fades: ov['anim'] = {'opacity':sorted(fades,key=lambda k:k['t'])}
    return doc


def build(edit):
    doc = document(edit)
    path = edit.record('doc.json')
    save(path, doc)
    start = 0
    for scene in doc['scenes']:
        end = start + scene['duration']
        print(f"{scene['id']}: {start:g} to {end:g} s; {len(scene['layers'])} layers.")
        start = end
    print(f'Document SHA-256: {jobs.sha256_file(path)}. Run create next.')


PROJECT = re.compile(r'file:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}')


def current_doc(edit):
    path = edit.record('doc.json')
    if not path.is_file() or assemble.load(path) != document(edit):
        raise Stop('Run build for this edit before using its project.')
    return path, jobs.sha256_file(path)


def create(edit, root, again):
    path, digest = current_doc(edit)
    store = edit.record('project.json')
    old = assemble.load(store) if store.exists() else {}
    history = old.get('history', []) + ([{k:v for k,v in old.items() if k != 'history'}] if old else [])
    if old.get('outcome') == 'unknown' and not again:
        raise Stop(f"Look in the Krea Drive for {old['name']} before creating again. Only create --again can send another request.")
    if old.get('outcome') == 'created' and old['sha256'] == digest:
        raise Stop('This document already has a project. Run check next.')
    for index, previous in enumerate(history[:-1]):
        if previous.get('outcome') == 'created' and previous['sha256'] == digest:
            record = {**previous, 'history': history[:index]+history[index+1:]}
            record.pop('checked', None)
            save(store, record)
            raise Stop('This document already has an earlier project. Nothing was sent. Run check next.')
    if not again and any(r['sha256'] == digest and r['outcome'] == 'unknown' for r in history[:-1]):
        raise Stop('An earlier creation of this document has an unknown outcome. Look in the Krea Drive before using create --again.')
    manifest = edit.root/'film.json'
    code = assemble.load(manifest).get('code') if manifest.is_file() else None
    name = f'{code or edit.root.name} {edit.output.stem}'
    record = dict(name=name, sha256=digest, at=jobs.now(), outcome='unknown', history=history)
    save(store, record)  # Durable even if the gateway or this process dies during create.
    reply = jobs.bridge(root, ['motion','create','krea','--name',name,'--doc-file',str(path)])
    if isinstance(reply,dict) and reply.get('ok') is False and reply.get('code') in jobs.NOT_SENT:
        if old: save(store,old)
        else: store.unlink()
        raise Stop('The gateway refused the project. Correct the request before running create again.')
    data = reply.get('data') if isinstance(reply,dict) and reply.get('ok') is True else None
    if not (isinstance(data,dict) and PROJECT.fullmatch(str(data.get('project'))) and type(data.get('revision')) is int and isinstance(data.get('url'),str) and data['url'].startswith('https://')):
        raise Stop(f'OUTCOME UNKNOWN. Look in the Krea Drive for {name} before using create --again.')
    record.update(project=data['project'], url=data['url'], revision=data['revision'], created_revision=data['revision'], outcome='created')
    save(store,record)
    print(f"Created {name}: {data['url']}. Run check next.")


def current_project(edit):
    _, digest = current_doc(edit)
    store = edit.record('project.json')
    record = assemble.load(store) if store.is_file() else {}
    if (record.get('outcome') != 'created' or record.get('sha256') != digest or
            not PROJECT.fullmatch(str(record.get('project')))):
        raise Stop('Create a project for the current document first.')
    return store, record


def lint(root, project):
    data = call(root, ['motion','lint','krea',project])
    if data['project'] != project or type(data['revision']) is not int or not isinstance(data['issues'],list):
        raise Stop('The gateway returned an incomplete lint report. Run check again.')
    return data


def caption_lint(issues):
    advice = []
    blocking = False
    for issue in issues:
        if issue.get('kind') == 'craft:reading-time' and issue['severity'] == 'warn':
            detail = {k: issue.get(k) for k in ('sceneId', 't', 'message')}
            for k, value in detail.items():
                if isinstance(value, str):
                    detail[k] = ''.join(c if c.isprintable() else ' ' for c in value)[:240]
            advice.append(detail)
        elif issue['severity'] != 'info':
            blocking = True
    return advice, blocking


def timing_summary(count):
    return f"{count} {'caption is' if count == 1 else 'captions are'} up for less time than Krea advises for reading"


def require_created_revision(revision, rec):
    created = rec.get('created_revision', 0)  # Only legacy revision zero can still prove its origin.
    if (type(created) is not int or type(revision) is not int or type(rec['revision']) is not int
            or revision != created or rec['revision'] != created):
        raise Stop('The project revision changed in Krea since this edit was created. Motion exports only what it built. Make the change in edit.json, then run build and create again.')


def check(edit, root):
    store, rec = current_project(edit)
    project = rec['project']
    rec.pop('checked', None)
    save(store, rec)
    result = lint(root, project); revision = result['revision']
    require_created_revision(revision, rec)
    n = 1
    while (sheet := edit.record(f'contact_rev{revision}_{n}.jpg')).exists(): n += 1
    count = min(24,max(4,2*len(edit.rows)))
    with tempfile.TemporaryDirectory(dir=sheet.parent) as tmp:
        staged = Path(tmp)/sheet.name
        contact = call(root,['motion','contact','krea',project,'--count',str(count),'--output',str(staged)])
        require_created_revision(contact['revision'], rec)
        if contact['project'] != project or not staged.is_file() or not isinstance(contact['errors'],dict):
            raise Stop('The sheet and lint report must describe the same project. Run check again.')
        assemble.publish(staged, sheet)
    issues, errors = result['issues'],contact['errors']
    for issue in issues: print(f'Lint: {issue}')
    for layer_id, detail in errors.items(): print(f'Drawing error in {layer_id}: {str(detail)[:240]}')
    advice, blocking = caption_lint(issues)
    clean = not errors and not blocking
    rec.update(checked=dict(revision=revision,clean=clean,sheet=sheet.name,issues=issues,errors=errors,
                            caption_timing_advice=advice, blocking=blocking))
    save(store,rec)
    print(f'Look at {sheet}. '+('Ask before export.' if clean else 'Fix the issues and run check again.'))
    if clean and advice:
        print(f'{timing_summary(len(advice))}; this is usual for captions timed to speech. Look at the contact sheet and ask the user whether to accept the timing; if accepted, export needs --accept-caption-timing.')


def reviewed(edit):
    assemble.verify_takes(edit, False)
    # Local assembly supports pre-hash reviews with a warning. A paid export needs proof.
    movie = assemble.Film(edit.root/'film.json')
    required = {assemble.inside(edit.root,s['clip'],'clip') for s in edit.data['video'] if 'clip' in s}
    for scene in assemble.objects(movie.data,'scenes'):
        for _,folder,name,_ in assemble.usable_takes(movie,scene['id']):
            clip = assemble.inside(edit.root,name,'clip')
            if clip not in required: continue
            sidecar = assemble.inside(edit.root,(folder/'measures.json').relative_to(edit.root).as_posix(),'review')
            if sidecar.exists() and assemble.load(sidecar).get('sha256') == jobs.sha256_file(clip):
                required.remove(clip)
    if required: raise Stop('Record a fresh review hash for each clip before a paid export.')


def balance(root):
    total = call(root,['balance','krea'])['compute_units']['total']
    if type(total) not in (int,float) or not math.isfinite(total) or total < 0:
        raise Stop('No usable balance reading. Check the gateway.')
    return total


def require_timing_acceptance(advice, accepted, by):
    if advice and not accepted:
        raise Stop(f'{timing_summary(len(advice))}. Look at the contact sheet; if the user accepts the timing, run export again with --accept-caption-timing.')
    if advice and not re.search(r'\bcaption\b', by, re.I):
        raise Stop("The user's words must say that they accept the caption timing; include the word 'caption' in --by.")


def saved_version(receipt, rec):
    if not (isinstance(receipt,dict) and receipt.get('project') == rec['project'] and
            type(receipt.get('revision')) is int and receipt['revision'] == rec['revision'] and
            type(receipt.get('version')) is int and receipt['version'] > 0):
        raise Stop('No verified saved version for this inspected revision. Do not export latest. Use the local render instead.')
    return receipt['version']


def pin(edit, root, by):
    store, rec = current_project(edit)
    checked = rec.get('checked',{})
    if not (checked.get('clean') is True and checked.get('revision') == rec['revision']):
        raise Stop('Run check and inspect the clean sheet before requesting a saved version.')
    if len(set(by.casefold().split())) < 4: raise Stop('Record the user’s words approving this save.')
    if rec.get('pinned'):
        print(f"Already saved as version {saved_version(rec['pinned'], rec)}. Nothing sent.")
        return
    if rec.get('pin_started'): raise Stop('Previous save unconfirmed. Inspect version history; do not retry automatically.')
    rec['pin_started'] = dict(by=by, at=jobs.now()); save(store,rec)
    reply = jobs.bridge(root,['motion','pin','krea',rec['project'],'--revision',str(rec['revision'])])
    if isinstance(reply,dict) and reply.get('ok') is False and reply.get('code') in jobs.NOT_SENT:
        rec.setdefault('pin_refusals',[]).append(dict(rec.pop('pin_started'),code=reply['code']))
        save(store,rec)
        raise Stop('Save not sent. Resolve the refusal, then ask before running pin again.')
    if not isinstance(reply,dict) or reply.get('ok') is not True:
        raise Stop('Save outcome unknown. Inspect version history; do not retry automatically.')
    receipt = reply.get('data')
    version = saved_version(receipt,rec)
    rec['pinned'] = {k:receipt[k] for k in ('project','revision','version')}; save(store,rec)
    print(f"Inspected revision {rec['revision']} saved as version {version}. Ask separately before the unquoted export.")


def export(edit, root, args):
    store, rec = current_project(edit)
    checked = rec.get('checked',{})
    if checked.get('clean') is not True or checked.get('revision') != rec['revision']:
        raise Stop('Run check and look at a clean sheet for the current revision before exporting.')
    recorded_advice = checked.get('caption_timing_advice', [])
    if not isinstance(recorded_advice, list):
        raise Stop('The recorded caption timing advice is not a list. Run check again.')
    require_timing_acceptance(recorded_advice, args.accept_caption_timing, args.by)
    reviewed(edit)
    by = ' '.join(args.by.split())
    words = {w for w in re.findall(r'[^\W_]+', by.casefold()) if any(c.isalpha() for c in w)}
    if len(words) < 4: raise Stop('Record who approved, when, and their words (at least four distinct words containing letters).')
    exports = rec.setdefault('exports',[])
    closed = [x for x in exports if x['outcome'] != 'not sent']
    if closed and not args.another: raise Stop('An export was sent or its outcome is unknown. Check the Krea library before considering --another.')
    prior = (x for p in [rec, *rec.get('history', [])] for x in p.get('exports', []))
    if any(' '.join(x['by'].split()).casefold() == by.casefold() for x in prior):
        raise Stop('Ask for new words before another export of this film.')
    version = saved_version(rec.get('pinned'),rec)
    before = balance(root)
    result = lint(root,rec['project'])
    require_created_revision(result['revision'], rec)
    live_advice, blocking = caption_lint(result['issues'])
    if blocking:
        raise Stop('The latest lint has a warning or error. Resolve it and run check again.')
    require_timing_acceptance(live_advice, args.accept_caption_timing, by)
    row = dict(outcome='unknown', version=version, revision=result['revision'], project=rec['project'], at=jobs.now(), size=args.size, by=by, before=before)
    if live_advice or recorded_advice:
        row['accepted_caption_timing'] = live_advice
        row['recorded_caption_timing'] = recorded_advice
        earlier, latest = len(recorded_advice), len(live_advice)
        if earlier == latest:
            print(f"Caption timing was accepted against Krea's advice for {latest} caption{'s' if latest != 1 else ''}.")
        else:
            print(f"Caption timing was accepted against Krea's advice: {earlier} in the check, {latest} in the read just before the send.")
    exports.append(row)
    save(store,rec)  # Under the exclusive lock: a crash here closes this attempt rather than resending.
    print(f'An export cannot be quoted. Nothing limits its cost except the balance ({before:g} units). The balance before is recorded and compared after. Exporting inspected revision {result["revision"]}, saved version {version}.',flush=True)
    reply = jobs.bridge(root,['motion','export','krea',rec['project'],'--version',str(version),'--size',args.size,'--confirm-charge'],timeout=240)
    if isinstance(reply,dict) and reply.get('ok') is False and reply.get('code') in jobs.NOT_SENT:
        row.update(outcome='not sent',code=reply['code']); save(store,rec)
        raise Stop('The export was not sent. Check the refusal and the request before trying again.')
    data = reply.get('data') if isinstance(reply,dict) and reply.get('ok') is True else None
    if not (isinstance(data,dict) and all(isinstance(data.get(k),str) and data[k].strip() for k in ('id','status'))):
        raise Stop('OUTCOME UNKNOWN. Look in the Krea library; do not send this export again.')
    row.update(outcome='sent',id=data['id'],status=data['status']); save(store,rec)
    print(f"Export sent once: {data['id']}. Run collect later.")


def download(edit, url):
    import urllib.request
    from image_job import require_https, SecureRedirect
    require_https(url)
    limit = min(2 << 30,int(os.getenv('MOTION_MAX_BYTES',2 << 30)))
    if limit <= 0: raise Stop('Choose a positive download limit.')
    with tempfile.TemporaryDirectory(dir=edit.record('doc.json').parent) as tmp:
        part = Path(tmp)/'download.mp4'
        opener = urllib.request.build_opener(SecureRedirect())
        with opener.open(url,timeout=300) as response, part.open('xb') as f:
            total = 0
            while chunk := response.read(min(1 << 20,limit+1-total)):
                total += len(chunk)
                if total > limit: raise Stop('The picture exceeds the download limit. Check the export before collecting again.')
                f.write(chunk)
        with part.open('rb') as f:
            if f.read(12)[4:8] != b'ftyp': raise Stop('No MP4 signature. Check the output and run collect again.')
        if not assemble.stream(assemble.probe(part),'video'):
            raise Stop('The MP4 has no picture. Check the export and run collect again.')
        n = 1
        while (path := edit.record(f'picture_{n}.mp4')).exists() or path == edit.output:
            n += 1
        assemble.publish(part,path)
        return path


def sound_for_picture(edit, tmp, seconds):
    if edit.length <= seconds or not assemble.has_sound(edit):
        return assemble.render_sound(edit, tmp)
    # Trim PCM, not AAC packets, so the shared encoder meters the actual soundtrack.
    assemble.mix_sound(edit, tmp)
    kept = math.floor(seconds * 1000) / 1000  # MP4 edit-list durations use milliseconds.
    assemble.tool(['ffmpeg','-nostdin','-v','error','-n','-i','mix.wav','-af',f'atrim=duration={kept}',
                   '-c:a','pcm_f32le','trimmed.wav'],tmp)
    (tmp/'trimmed.wav').replace(tmp/'mix.wav')
    target = edit.data['audio'].get('loudness', -14)
    return assemble.encode(tmp, target, edit, audio_only=True)


def collect(edit, root):
    store, rec = current_project(edit)
    exports = rec.get('exports',[])
    row = next((r for r in reversed(exports) if r['outcome'] != 'not sent'),None)
    if not row or row.get('outcome') != 'sent' or not row.get('id') or row['project'] != rec['project']:
        raise Stop('No confirmed job to collect. Check the project and the Krea library.')
    path = edit.output
    if path.exists() or path.with_suffix('.measures.json').exists():
        raise Stop('Output already exists. Choose a new name.')
    if 'picture' in row:
        picture = edit.record(row['picture'])
        if jobs.sha256_file(picture) != row['picture_sha256']:
            raise Stop('The saved picture changed. Check the download record.')
    else:
        data = call(root,['motion','status','krea',row['id']])
        if data['id'] != row['id']: raise Stop('The status belongs to another job. Run collect again.')
        if data['status'] in ('failed','cancelled'): raise Stop(f"The export is {data['status']}. Check the Krea library.")
        if data['status'] != 'completed':
            print(f"The export is {data['status']}. Run collect later."); return
        picture = download(edit,data['outputUrl'])
        row.update(picture=picture.name,picture_sha256=jobs.sha256_file(picture),status='completed'); save(store,rec)
    if 'after' not in row:
        row['after'] = balance(root); row['difference'] = row['before']-row['after']; save(store,rec)
    print(f"Balance change: {row['difference']:g} units. Other spending in between is included.")
    info = assemble.probe(picture); vid = assemble.stream(info,'video')
    seconds = float(vid.get('duration') or info['format']['duration'])
    if not math.isfinite(seconds) or abs(seconds-edit.length) > 2/edit.data['fps'] + 1e-9:
        raise Stop(f'The picture is {seconds:g} s and the edit is {edit.length:g} s, more than two frames apart. No sound was added. The export was already made and may have been charged. Look at the picture kept at {picture}. Changing the edit requires build, create, check and a new export.')
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        tmp = Path(tmp); stats = sound_for_picture(edit,tmp,seconds)
        audio = ['-i',tmp/'sound.m4a','-map','0:v:0','-map','1:a:0'] if stats is not None else ['-map','0:v:0']
        assemble.tool(['ffmpeg','-nostdin','-v','error','-n',*assemble.DEMUX,'-i',picture,*audio,'-c','copy','-movflags','+faststart',tmp/'film.mp4'])
        if stats is None: stats = dict(input_i=-math.inf,input_tp=-math.inf,loudness_limited_by_peak=False)
        extra = {k:row[k] for k in ('project','size','before','after','difference')}; extra['job']=row['id']
        assemble.publish_film(edit,tmp,path,stats,extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for cmd in ('upload','build','create','check','pin','export','collect'):
        p = sub.add_parser(cmd)
        p.add_argument('file', type=Path)
        p.add_argument('--dshproxy')
        if cmd == 'pin': p.add_argument('--by', required=True)
        if cmd == 'create': p.add_argument('--again', action='store_true')
        if cmd == 'export':
            p.add_argument('--size', required=True, choices=('480p','720p','1080p','4k'))
            p.add_argument('--by', required=True)
            p.add_argument('--another', action='store_true')
            p.add_argument('--accept-caption-timing', action='store_true',
                           help="accept Krea's reading-time warnings after the user reviews the contact sheet")
    args = parser.parse_args()
    try:
        edit = FilmEdit(args.file.resolve())
        from contextlib import ExitStack
        from image_job import exclusive
        with ExitStack() as locks:
            try:
                locks.enter_context(exclusive(edit.record('.motion.lock')))
            except Stop:
                raise Stop('Another Motion step is in progress. Wait for it before continuing.') from None
            if args.command == 'build':
                build(edit)
            else:
                root = gateway(args)
                if args.command == 'upload':
                    edit.show()
                    assets(edit, root)
                    print('Pictures uploaded. Run build next.')
                elif args.command == 'create': create(edit, root, args.again)
                elif args.command == 'pin': pin(edit, root, args.by)
                elif args.command == 'check': check(edit, root)
                elif args.command == 'export': export(edit, root, args)
                else: collect(edit, root)
    except (Stop, assemble.Stop) as exc:
        print(f'Stopped. {exc}')
        return 1
    except (ValueError, OSError, TypeError, AttributeError, KeyError, IndexError, ArithmeticError, RecursionError, HTTPException) as exc:
        print(f'Stopped. Cannot use this file or record ({exc}). Check the edit and the Motion records before continuing.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
