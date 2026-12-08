"""Prepare a local two-still Motion timing probe, or read central patch pixels from a rendered picture. Never contacts a provider."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from PIL import Image


def measure(path):
    for t in (.76,1,1.24,1.52,1.76,2,2.24,2.52,3.04):
        raw = subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',str(path),'-frames:v','1',
            '-vf','scale=320:180,crop=20:20:150:80,format=gray','-f','rawvideo','-'])
        if len(raw)!=400: raise ValueError(f'No complete sample at {t:g} s')
        print(f'{t:.2f} s: {sum(raw)/len(raw):.1f}')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path); parser.add_argument('--measure',action='store_true')
    a=parser.parse_args()
    if a.measure: return measure(a.path)
    a.path.mkdir(exist_ok=False,parents=True)
    for name,color,size in [('field','black',(320,180)),('patch','white',(64,64))]:
        Image.new('RGB',size,color).save(a.path/(name+'.png'))
    edit=dict(width=320,height=180,fps=25,video=[dict(card='field.png',seconds=3.2)],audio={'clips':0},
              overlays=[dict(image='patch.png',start=1,end=3,x=128,y=58,fade_in=.5,fade_out=.5)],output='post/probe.mp4')
    manifest=a.path/'edit.json'; manifest.write_text(json.dumps(edit,indent=2),encoding='utf8')
    subprocess.run([sys.executable,Path(__file__).resolve().parents[1]/'scripts/assemble.py','render',manifest,'--draft'],check=True)
    measure(a.path/'post/probe_draft.mp4')


if __name__ == '__main__': main()
