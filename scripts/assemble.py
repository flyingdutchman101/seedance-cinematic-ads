"""Propose, check and render a film edit locally. Times are in seconds."""
import argparse
import json
import math
import os
import re
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction

from film import Film, objects, take_state
from review_clip import clip_sha256


class Stop(ValueError):
    pass


def load(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, RecursionError) as exc:
        raise Stop(f'Check {path.name}: {exc}.') from exc


# Accept local audiovisual files, not playlists or concat scripts with nested URLs.
DEMUX = ['-protocol_whitelist', 'file', '-format_whitelist',
         'mov,matroska,webm,avi,mpeg,mpegts,ogg,wav,flac,mp3,aac,aiff,image2,png_pipe,jpeg_pipe,webp_pipe,bmp_pipe,tiff_pipe']


def tool(args, cwd=None):
    r = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, encoding='utf8', errors='replace')
    if r.returncode:
        raise Stop(f'Check the media or {args[0]} installation: {r.stderr.strip()[-600:]}')
    return r


def probe(path):
    return json.loads(tool(['ffprobe','-v','error', *DEMUX,'-show_streams','-show_format','-of','json',path]).stdout)


def inside(root, name, label):
    if not isinstance(name,str) or not name.strip() or PureWindowsPath(name).anchor or Path(name).anchor:
        raise Stop(f'{label}: choose a relative path inside the film folder.')
    p = (root/name).resolve()
    if not p.is_relative_to(root):
        raise Stop(f'{label}: keep {name} inside the film folder.')
    return p


def fields(obj, required, optional, label):
    if not isinstance(obj,dict): raise Stop(f'{label}: supply an object.')
    missing = set(required.split()) - obj.keys()
    unknown = obj.keys() - set((required+' '+optional).split())
    if missing or unknown:
        raise Stop(f'{label}: check the missing or unknown fields: {", ".join(sorted(missing|unknown))}.')


def number(obj,key,label, *, integer=False, minimum=None):
    n = obj[key]
    if type(n) not in ((int,) if integer else (int,float)) or not math.isfinite(n) or (minimum is not None and n < minimum):
        raise Stop(f'{label}: set {key} to a valid {"whole number" if integer else "number"}.')
    return n


def entries(obj,key,label):
    items = obj.get(key,[])
    if not isinstance(items,list): raise Stop(f'{label}.{key}: supply a list.')
    for i, item in enumerate(items): yield item, f'{label}.{key}[{i}]'


def window(a,b,length,label):
    if a < 0 or a >= b or b > length + 1e-9:
        raise Stop(f'{label}: choose an increasing interval inside the {length:g} s timeline.')


def stream(info,kind):
    return next((s for s in info['streams'] if s['codec_type']==kind), {})


def image(info,label):
    if info['format']['format_name'] not in ('image2','png_pipe','jpeg_pipe','webp_pipe','bmp_pipe','tiff_pipe'):
        raise Stop(f'{label}: supply a still image.')
    return stream(info,'video')


class Edit:
    def __init__(self, path):
        self.root = path.parent
        self.data = d = load(path)
        self.rows = []
        self.notes = []
        self.media = {}
        self.length = 0
        fields(d,'width height fps video audio output','overlays captions','edit')
        for key,upper in [('width',7680),('height',4320)]:
            value = number(d,key,'edit',integer=True)
            if not 16 <= value <= upper or value % 2:
                raise Stop(f'Choose an even {key} from 16 to {upper}.')
        if not 1 <= number(d,'fps','edit') <= 120: raise Stop('Choose an fps from 1 to 120.')
        if isinstance(d['video'],list) and len(d['video']) > 500: raise Stop('video: use at most 500 segments.')
        self.output = inside(self.root, d['output'], 'output')
        if self.output.suffix.lower() != '.mp4' or not self.output.is_relative_to(self.root/'post'):
            raise Stop('output: choose an .mp4 filename under post/.')
        if not d['video']: raise Stop('video: add at least one clip or card.')
        for seg,label in entries(d,'video','edit'):
            is_clip = isinstance(seg,dict) and 'clip' in seg
            fields(seg,'clip in out' if is_clip else 'card seconds','gain' if is_clip else '',label)
            if 'gain' in seg: number(seg,'gain',label,minimum=0)
            name = seg['clip' if is_clip else 'card']
            info = self.source(name,label)
            if is_clip:
                a,b = (number(seg,k,label) for k in ('in','out'))
                vid = stream(info,'video')
                duration = vid.get('duration') or info['format'].get('duration')
                if not vid or not duration: raise Stop(f'{label}: choose a video with a known length.')
                window(a,b,float(duration),label)
            else:
                image(info,label)
                a,b = 0, number(seg,'seconds',label)
            if b-a < 0.2-1e-9: raise Stop(f'{label}: keep at least 0.2 s.')
            start = self.length
            self.length = round(start + b-a, 9)
            if self.length > 3600: raise Stop('video: keep the film within 3600 seconds.')
            self.rows.append({'source':name,'in':a,'out':b,'start':start,'end':self.length})
        for kind in ('overlays','captions'):
            for item,label in entries(d,kind,'edit'):
                overlay = kind=='overlays'
                fields(item,'image start end x y' if overlay else 'text start end','fade_in fade_out' if overlay else '',label)
                a,b = (number(item,k,label) for k in ('start','end'))
                window(a,b,self.length,label)
                if overlay:
                    vid = image(self.source(item['image'],label),label)
                    for pos,size in [('x','width'),('y','height')]:
                        p = number(item,pos,label,integer=True,minimum=0)
                        if p+vid[size] > d[size]: raise Stop(f'{label}: move the image inside the frame.')
                    for k in ('fade_in','fade_out'):
                        if k in item and number(item,k,label,minimum=0) > b-a+1e-9:
                            raise Stop(f'{label}: shorten {k} to fit the overlay.')
                else:
                    text = item['text']
                    if not isinstance(text,str) or not text.strip() or not text.isprintable():
                        raise Stop(f'{label}: write one nonempty line of text.')
                    if any(ord(c) > 0xffff for c in text):
                        raise Stop(f'{label}: the usual fonts cannot draw characters outside the Basic Multilingual Plane.')
                    limit = int(d['width']*0.9/(0.55*caption_size(d['height'])))
                    if len(text) > limit: raise Stop(f'{label}: shorten {text!r}; {limit} characters fit.')
                self.notes.append(f"{kind} {item.get('image',item.get('text'))}: {item['start']:g} to {item['end']:g}")
        audio = d['audio']
        fields(audio,'clips','music extra loudness','audio')
        number(audio,'clips','audio',minimum=0)
        if 'loudness' in audio and not -70 <= number(audio,'loudness','audio') <= -5:
            raise Stop('audio.loudness: choose a loudness from -70 to -5 LUFS.')
        for kind in ('music','extra'):
            for item,label in entries(audio,kind,'audio'):
                music = kind=='music'
                fields(item,'file gain' if music else 'file gain at','loud at source_in' if music else '',label)
                number(item,'gain',label,minimum=0)
                info = self.source(item['file'],label)
                if not stream(info,'audio'): raise Stop(f'{label}: choose a file with sound.')
                at = number(item,'at',label) if 'at' in item else 0
                if 'source_in' in item and number(item,'source_in',label,minimum=0) >= float(info['format']['duration']):
                    raise Stop(f'{label}: choose a source_in before the end of the music file.')
                end = self.length if music else at+float(info['format']['duration'])
                window(at,end,self.length,label)
                self.notes.append(f"{kind} {item['file']}: {at:g} to {end:g}")
                windows = []
                for win,scope in entries(item,'loud',label):
                    fields(win,'from to gain','',scope)
                    number(win,'gain',scope,minimum=0)
                    window(number(win,'from',scope),number(win,'to',scope),self.length,scope)
                    windows.append((win['from'],win['to']))
                    self.notes.append(f"Louder: {win['from']:g} to {win['to']:g}")
                windows.sort()
                if any(a[1] > b[0] for a,b in zip(windows,windows[1:])):
                    raise Stop(f'{label}: loud windows must not overlap.')

    def source(self,name,label):
        path = inside(self.root,name,label)
        if name not in self.media:
            if not path.is_file(): raise Stop(f'{label}: provide a readable file for {name}.')
            try:
                self.media[name] = probe(path)
            except Stop as exc:
                raise Stop(f'{label}: {exc}') from exc
        return self.media[name]

    def show(self):
        for r in self.rows:
            print('{source}: {in:g} to {out:g} -> {start:g} to {end:g}'.format(**r))
        for note in self.notes:
            print(note)
        line = f'Edit: {self.length:g} s'
        manifest = self.root/'film.json'
        if manifest.exists():
            planned = sum(s['seconds'] for s in objects(Film(manifest).data,'scenes'))
            line += f'; planned: {planned:g} s'
        print(line + '.')


def usable_takes(film,scene):
    root = Path(film.root)
    for number,folder in reversed(film.takes(scene)):
        folder = Path(folder)
        status = folder/'status.json'
        for entry in (status,folder/'review.md'):
            inside(root,entry.relative_to(root).as_posix(),scene)
        if not status.is_file(): continue
        record = load(status)
        if not isinstance(record,dict): raise Stop(f'Check {scene}/take{number}/status.json.')
        state = take_state(str(folder))
        if not state.startswith('completed, clip saved, reviewed: '): continue
        verdict = state.partition('reviewed: ')[2]
        if verdict.casefold().startswith(('reject','redo')): continue
        clip = record['clip']
        if inside(root,clip,scene).is_file(): yield number,folder,clip,verdict


def propose(manifest):
    film = Film(manifest)
    root = Path(film.root)
    video = []
    for scene in objects(film.data,'scenes'):
        sid = scene['id']
        choice = next(usable_takes(film,sid),None)
        if not choice:
            print(f'{sid}: missing. Collect and review a usable take.')
            continue
        n,folder,clip,verdict = choice
        info = probe(root/clip)
        duration = float(stream(info,'video').get('duration') or info['format']['duration'])
        measures = inside(root,(folder/'measures.json').relative_to(root).as_posix(),sid)
        try:
            transcript = (load(measures).get('transcript') or {}) if measures.exists() else {}
            times = [word['t'] for seg in transcript.get('segments',[]) for word in seg['words']] if transcript.get('ok') else []
            end = transcript['segments'][-1]['end'] if times else 0
            if type(end) not in (int,float) or not math.isfinite(end) or (times and end < max(times)):
                raise ValueError('invalid transcript end')
            if any(type(t) not in (int,float) or not math.isfinite(t) or not 0 <= t <= duration for t in times):
                raise ValueError('word time outside clip')
        except (AttributeError,TypeError,KeyError,ValueError) as exc:
            raise Stop(f'{sid}/take{n}: check the word timings in measures.json.') from exc
        a,b = (max(0,min(times)-0.3),min(duration,end+0.4)) if times else (0,duration)
        video.append({'clip':clip,'in':round(a,9),'out':round(b,9)})
        print(f'{sid}: take{n}, {verdict}; {"timed words" if times else "no timed words; whole clip"}, {a:g} to {b:g}.')
    data = {'width':1920,'height':1080,'fps':24,'video':video,'audio':{'clips':1},'output':'post/film_v1.mp4'}
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp)/'proposal'
        staged.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8',newline='\n')
        staged.replace(root/'edit.proposed.json')
    print('Inspect edit.proposed.json and copy the cuts you want into edit.json.')


class Graph:
    """Keep external paths in input arguments, not in the ffmpeg filter language."""
    def __init__(self,edit,tmp):
        self.edit,self.tmp = edit,tmp
        self.inputs,self.filters = [],[]
        self.count = 0

    def input(self,name,*options):
        self.inputs.extend([*DEMUX,*options,'-i',inside(self.edit.root,name,'source')])
        self.count += 1
        return self.count-1

    def run(self,*output):
        tool(['ffmpeg','-nostdin','-v','error','-n',*self.inputs,'-filter_complex',';'.join(self.filters),*output],self.tmp)


def mix_sound(edit,tmp):
    g = Graph(edit,tmp)
    audio = edit.data['audio']
    for i,(seg,r) in enumerate(zip(edit.data['video'],edit.rows)):
        name,a,b = r['source'],r['in'],r['out']
        dur = b-a
        if 'clip' in seg and stream(edit.media[name],'audio'):
            j = g.input(name)
            src = f"[{j}:a:0]atrim=start={a}:end={b},asetpts=PTS-STARTPTS,volume={seg.get('gain',1)}"
        else:
            src = 'anullsrc=r=48000:cl=stereo'
        g.filters.append(f'{src},aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=duration={dur},'
                         f'afade=t=in:d=0.02,afade=t=out:st={dur-0.02}:d=0.02[a{i}]')
    g.filters.append(''.join(f'[a{i}]' for i in range(len(edit.rows)))+
                     f"concat=n={len(edit.rows)}:v=0:a=1,volume={audio['clips']}[clips]")
    stems = ['[clips]']
    for music in audio.get('music',[]):
        j = g.input(music['file'],'-stream_loop','-1')
        gain = str(music['gain'])
        for win in music.get('loud',[]):
            ramp = min(0.05,(win['to']-win['from'])/2)
            weight = f"clip(min(t-{win['from']},{win['to']}-t)/{ramp},0,1)"
            gain += f"+({win['gain']}-{music['gain']})*{weight}"
        label = f'[bed{j}]'
        offset = music.get('source_in',0)
        delay = round(music.get('at',0)*48000)
        g.filters.append(f"[{j}:a:0]asetpts=PTS-STARTPTS,atrim=start={offset},asetpts=PTS-STARTPTS,aresample=48000,"
                         f"adelay={delay}S:all=1,asetpts=N/SR/TB,atrim=duration={edit.length},asetnsamples=n=48:p=0,volume='{gain}':eval=frame{label}")
        stems.append(label)
    for extra in audio.get('extra',[]):
        j = g.input(extra['file'])
        label = f'[extra{j}]'
        delay = round(extra['at']*48000)
        g.filters.append(f"[{j}:a:0]asetpts=PTS-STARTPTS,aresample=48000,volume={extra['gain']},adelay={delay}S:all=1{label}")
        stems.append(label)
    g.filters.append(''.join(stems)+f'amix=inputs={len(stems)}:normalize=0:duration=first[mix]')
    # A card-only edit still needs an input on builds that require one.
    if not g.inputs: g.input(edit.rows[0]['source'])
    g.run('-map','[mix]','-c:a','pcm_f32le','mix.wav')


def caption_size(height):
    return round(height * 0.055)


def caption_font():
    override = os.getenv('SEEDANCE_FONT')
    base = Path(Path.home().anchor)
    if override is not None:
        candidates = [Path(override)]
    elif 'SEEDANCE_FONT_DIR' in os.environ:
        folder = Path(os.environ['SEEDANCE_FONT_DIR'])
        candidates = [folder/f for f in ('arial.ttf','DejaVuSans.ttf','LiberationSans-Regular.ttf','segoeui.ttf')]
    else:
        candidates = [Path(os.environ[k])/'Fonts'/f for k in ('WINDIR','SystemRoot') if k in os.environ
                      for f in ('arial.ttf','segoeui.ttf')]
        candidates += [base/p for p in ('usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                                        'usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf',
                                        'usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf',
                                        'System/Library/Fonts/Supplemental/Arial.ttf','Library/Fonts/Arial.ttf')]
    for p in candidates:
        if p.is_file(): return p
    raise Stop('Set SEEDANCE_FONT to a readable sans-serif font file for the captions.')


def picture(edit,tmp,draft):
    g = Graph(edit,tmp)
    w,h,fps = (edit.data[k] for k in ('width','height','fps'))
    for i,(seg,r) in enumerate(zip(edit.data['video'],edit.rows)):
        j = g.input(r['source'])
        frames = round(r['end']*fps)-round(r['start']*fps)
        if frames < 1: raise Stop(f'video[{i}]: raise fps so each segment has a frame.')
        g.filters.append(f"[{j}:v:0]trim=start={r['in']}:end={r['out']},setpts=PTS-STARTPTS,"
                         f"scale=w='min({w},max(2,round({h}*dar/2)*2))':h='min({h},max(2,round({w}/dar/2)*2))',"
                         f'setsar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,'
                         f'format=yuv420p,tpad=stop_mode=clone:stop_duration={frames/fps+1},fps={fps},trim=end_frame={frames},setpts=PTS-STARTPTS[v{i}]')
    g.filters.append(''.join(f'[v{i}]' for i in range(len(edit.rows)))+f'concat=n={len(edit.rows)}:v=1:a=0[cut]')
    last = '[cut]'
    for i,ov in enumerate(edit.data.get('overlays',[])):
        a,b = ov['start'],ov['end']
        j = g.input(ov['image'],'-loop','1','-framerate',str(fps))
        chain = f'[{j}:v:0]trim=duration={b+1/fps},format=rgba'
        for kind,start,key in [('in',a,'fade_in'),('out',b-ov.get('fade_out',0),'fade_out')]:
            if ov.get(key): chain += f',fade=t={kind}:st={start}:d={ov[key]}:alpha=1'
        g.filters.append(chain+f'[tile{i}]')
        g.filters.append(f"{last}[tile{i}]overlay=x={ov['x']}:y={ov['y']}:enable='gte(t,{a})*lt(t,{b})'[over{i}]")
        last = f'[over{i}]'
    captions = edit.data.get('captions',[])
    if captions: shutil.copyfile(caption_font(),tmp/'font.ttf')
    for i,cap in enumerate(captions):
        (tmp/f'text{i}.txt').write_text(cap['text'],encoding='utf8')
        g.filters.append(f'{last}drawtext=fontfile=font.ttf:textfile=text{i}.txt:expansion=none:fontsize={caption_size(h)}:'
                         f'fontcolor=white:borderw={max(1,h//360)}:bordercolor=black:x=(w-tw)/2:y=h*0.83-th/2:'
                         f"enable='gte(t,{cap['start']})*lt(t,{cap['end']})'[cap{i}]")
        last = f'[cap{i}]'
    w,h = (max(2,w//4*2),max(2,h//4*2)) if draft else (w,h)
    g.filters.append(f'{last}scale={w}:{h}[picture]')
    g.run('-map','[picture]','-r',str(fps),'-c:v','libx264','-preset','ultrafast' if draft else 'slow',
          '-crf','22' if draft else '17','-pix_fmt','yuv420p','picture.mp4')


def levels(path,target):
    result = tool(['ffmpeg','-nostdin','-hide_banner','-nostats','-i',path,'-vn','-af',
                   f'loudnorm=I={target}:TP=-2.5:print_format=json','-f','null','-'])
    return json.loads(result.stderr[result.stderr.rfind('{'):result.stderr.rfind('}')+1])


def encoded_levels(path):
    log = tool(['ffmpeg','-nostdin','-hide_banner','-nostats','-i',path,'-vn','-af','ebur128=peak=true',
                '-f','null','-']).stderr.rpartition('Summary:')[2]
    integrated = re.search(r'\bI:\s+(-?[\d.]+|-inf) LUFS',log)
    peak = re.search(r'Peak:\s+(-?[\d.]+|-inf) dBFS',log)
    if not integrated or not peak: raise Stop('Cannot read the encoded EBU meter. Check the ffmpeg build.')
    i = float(integrated[1])
    tp = float(peak[1])
    if tp == PEAK_LIMIT:
        # The summary rounds to tenths: a displayed -1.5 can actually be -1.46.
        # Read the same meter's linear peak. Pad only this peak scan to flush its final block.
        filt = 'apad=pad_dur=0.1,ebur128=peak=true:metadata=1,ametadata=mode=print:key=lavfi.r128.true_peak'
        detail = tool(['ffmpeg','-nostdin','-hide_banner','-nostats','-i',path,'-vn','-af',filt,'-f','null','-']).stderr
        values = re.findall(r'lavfi\.r128\.true_peak=([\d.]+)',detail)
        if not values: raise Stop('Cannot verify a borderline true peak. No film was published.')
        # Linear metadata has three decimal places. Use the high end of its rounding interval.
        tp = 20*math.log10(max(map(float,values))+0.0005)
    return {'input_i':i if i > -70 else -math.inf, 'input_tp':tp}


def mux(tmp,audio,filt,out,*,audio_only=False):
    inputs = ['-i',audio,'-map','0:a'] if audio_only else ['-i','picture.mp4','-i',audio,'-map','0:v','-map','1:a','-c:v','copy']
    tool(['ffmpeg','-nostdin','-v','error','-n',*inputs,'-af',filt,'-ar','48000','-c:a','aac','-b:a','192k','-movflags','+faststart',out],tmp)


PEAK_LIMIT = -1.5
ENCODER_MARGIN = 1.0


def correction(target,integrated,peak):
    if peak > PEAK_LIMIT: return PEAK_LIMIT-peak-0.2
    if not math.isfinite(integrated) or abs(target-integrated) <= 0.3: return None
    gain = target-integrated
    if gain > 0 and peak+gain+ENCODER_MARGIN > PEAK_LIMIT: return None
    return gain


def finish_sound(tmp,source,target,adjust_loudness,*,audio_only=False):
    """Meter every AAC encode; publish only a measured, compliant result."""
    final = tmp/('sound.m4a' if audio_only else 'film.mp4')
    total_gain = 0.0

    def encode_and_measure():
        # Always encode from PCM. Corrections accumulate, but codec losses do not.
        mux(tmp,source,f'volume={total_gain}dB','candidate.mp4',audio_only=audio_only)
        (tmp/'candidate.mp4').replace(final)
        return encoded_levels(final)

    stats = encode_and_measure()
    if adjust_loudness and stats['input_tp'] <= PEAK_LIMIT:
        gain = correction(target,stats['input_i'],stats['input_tp'])
        if gain is not None and math.isfinite(gain):
            total_gain += gain
            stats = encode_and_measure()

    attenuations = 0
    while stats['input_tp'] > PEAK_LIMIT:
        if attenuations == 3:
            raise Stop(f'The encoded true peak is still {stats["input_tp"]:g} dBTP after three attenuation passes. Lower the peaks in the sources; no film was published.')
        total_gain += correction(target,stats['input_i'],stats['input_tp'])
        attenuations += 1
        stats = encode_and_measure()

    deficit = target-stats['input_i']
    limited = (adjust_loudness and math.isfinite(deficit) and deficit > 1.0 and
               (attenuations > 0 or stats['input_tp']+deficit+ENCODER_MARGIN > PEAK_LIMIT))
    if limited:
        print(f"The export is {deficit:.1f} LU below target because the material's peaks are high for its loudness.")
    stats['loudness_limited_by_peak'] = limited
    return stats


def has_sound(edit):
    audio = edit.data['audio']
    active = (audio['clips'] and any('clip' in s and s.get('gain',1) and stream(edit.media[s['clip']],'audio') for s in edit.data['video']))
    active = active or any(m['gain'] or any(w['gain'] for w in m.get('loud',[])) for m in audio.get('music',[]))
    return bool(active or any(e['gain'] for e in audio.get('extra',[])))


def encode(tmp,target,edit,*,audio_only=False):
    if not has_sound(edit):
        print('No sound source is active: rendering silence without loudness normalisation.')
        return finish_sound(tmp,'mix.wav',target,False,audio_only=audio_only)
    stats = levels(tmp/'mix.wav',target)
    measured = float(stats['input_i'])
    if target-measured > 20 and (math.isfinite(measured) or edit.length >= 0.4):
        raise Stop('The mix is nearly silent. Raising it would only raise noise. Check audio.clips, the music gain, or choose a lower target.')
    filt = f'loudnorm=I={target}:TP=-2.5'
    if all(math.isfinite(float(stats[k])) for k in ('input_i','input_tp','input_lra','input_thresh','target_offset')):
        filt += (':measured_I={input_i}:measured_TP={input_tp}:measured_LRA={input_lra}'
                 ':measured_thresh={input_thresh}:offset={target_offset}:linear=true').format(**stats)
    elif not math.isfinite(float(stats['input_i'])):
        # Silence (and audio shorter than an EBU block) has no integrated target.
        peak = float(stats['input_tp'])
        filt = f'volume={min(0,-2.5-peak)}dB' if math.isfinite(peak) else 'anull'
    # Keep the normalised PCM: any correction is one fixed gain, not a second lossy generation.
    tool(['ffmpeg','-nostdin','-v','error','-n','-i','mix.wav','-af',filt,'-ar','48000','-c:a','pcm_f32le','norm.wav'],tmp)
    return finish_sound(tmp,'norm.wav',target,True,audio_only=audio_only)


def render_sound(edit,tmp):
    """Write metered sound.m4a in an empty work folder, or return None for no sound."""
    if not has_sound(edit): return None
    mix_sound(edit,tmp)
    return encode(tmp,edit.data['audio'].get('loudness', -14),edit,audio_only=True)


def verify_takes(edit,draft):
    manifest = edit.root/'film.json'
    if not manifest.exists():
        if not draft: raise Stop('Cannot check the clips. Use --draft or put the edit in the film folder beside film.json.')
        print('Warning: without film.json the clips were not checked against reviewed takes.')
        return
    film = Film(manifest)
    wanted = {inside(edit.root,s['clip'],'clip'):s['clip'] for s in edit.data['video'] if 'clip' in s}
    found = set()
    for scene in objects(film.data,'scenes'):
        for n,folder,name,_ in usable_takes(film,scene['id']):
            clip = inside(edit.root,name,'clip')
            if clip not in wanted: continue
            found.add(clip)
            if draft: continue
            label = f"{scene['id']}/take{n} ({name})"
            measures = inside(edit.root,(folder/'measures.json').relative_to(edit.root).as_posix(),label)
            data = load(measures) if measures.is_file() else {}
            if not isinstance(data,dict): raise Stop(f'Check measures.json for {label}.')
            if 'sha256' not in data:
                print(f'{label}: the clip could not be checked against its review (no recorded hash).')
            elif data['sha256'] != clip_sha256(clip):
                raise Stop(f'{label}: the clip differs from its reviewed bytes. Review the current clip.')
    missing = [name for clip,name in wanted.items() if clip not in found]
    if missing:
        message = 'Choose a collected clip of a usable reviewed take instead of '+', '.join(missing)+'.'
        if not draft: raise Stop(message)
        print('Warning: '+message)


def publish(source,destination):
    try:
        os.link(source,destination)
        return
    except FileExistsError:
        raise
    except OSError:
        pass  # Some filesystems cannot link. Still never open an existing name.
    output = destination.open('xb')
    try:
        with output, source.open('rb') as data:
            shutil.copyfileobj(data,output)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def render(edit,draft):
    path = edit.output
    if draft: path = path.with_stem(path.stem+'_draft')
    measures = path.with_suffix('.measures.json')
    if path.exists() or measures.exists(): raise Stop('Output already exists. Choose a new name.')
    verify_takes(edit,draft)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder)
        mix_sound(edit,tmp)
        picture(edit,tmp,draft)
        target = edit.data['audio'].get('loudness',-14)
        stats = encode(tmp,target,edit)
        publish_film(edit,tmp,path,stats)


def publish_film(edit,tmp,path,stats,extra=None):
    measures = path.with_suffix('.measures.json')
    output = tmp/'film.mp4'
    info = probe(output)
    vid = stream(info,'video')
    finite = lambda k: float(stats[k]) if math.isfinite(float(stats[k])) else None
    data = {'width':vid['width'],'height':vid['height'],'seconds':float(info['format']['duration']),
            'fps':float(Fraction(vid['avg_frame_rate'])),'has_sound':bool(stream(info,'audio')),
            'integrated_lufs':finite('input_i'),'true_peak_db':finite('input_tp'),'timeline':edit.rows,
            'loudness_limited_by_peak':stats['loudness_limited_by_peak'],
            'overlays':edit.data.get('overlays',[]),'captions':edit.data.get('captions',[]),'audio':edit.data['audio']}
    data.update(extra or {})
    report = tmp/'report.json'
    report.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8',newline='\n')
    # Never replace either name, including when a second render wins the race.
    try:
        publish(output,path)
        try: publish(report,measures)
        except BaseException:
            path.unlink()
            raise
    except FileExistsError as exc:
        raise Stop('Output already exists. Choose a new name.') from exc
    print(f'Saved {path.name} and {measures.name}. Watch and listen to the result.')


def main():
    for console in (sys.stdout,sys.stderr):
        if hasattr(console,'reconfigure'): console.reconfigure(errors='backslashreplace')
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    for cmd in ('check','render','propose'):
        p = sub.add_parser(cmd)
        p.add_argument('file',type=Path)
        if cmd=='render': p.add_argument('--draft',action='store_true')
    args = parser.parse_args()
    try:
        path = args.file.resolve()
        if args.command=='propose':
            propose(path)
        else:
            edit = Edit(path)
            edit.show()
            if args.command=='render': render(edit,args.draft)
    except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError) as exc:
        print(f'Stopped. {exc}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
