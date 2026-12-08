"""Draw one local overhead setup. Coordinates: percentages from top left. No network or manifest writes."""
import argparse
import math
from pathlib import Path
from PIL import Image, ImageDraw


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    for key, default in [('camera',(50,87)),('start',(25,55)),('end',(60,38))]:
        p.add_argument('--'+key,nargs=2,type=int,metavar=('X','Y'),default=default)
    a = p.parse_args()
    if a.out.suffix.lower() != '.png' or any(not 5 <= n <= 95 for xy in (a.camera,a.start,a.end) for n in xy):
        p.error('Choose a new PNG and positions between 5 and 95 percent.')
    point = lambda xy: (round(xy[0]*9.6),round(xy[1]*5.4))
    cam, start, end = map(point,(a.camera,a.start,a.end))
    if cam == start: p.error('Camera and subject must be apart.')
    img = Image.new('RGB',(960,540),'#192328'); draw = ImageDraw.Draw(img)
    angle = math.atan2(start[1]-cam[1],start[0]-cam[0]); reach=math.dist(start,cam)*1.12
    ray = lambda th:(cam[0]+reach*math.cos(th),cam[1]+reach*math.sin(th))
    draw.polygon([cam,ray(angle-.4),ray(angle+.4)],fill='#324a50')
    draw.rectangle((cam[0]-12,cam[1]-8,cam[0]+12,cam[1]+8),fill='#78cbd2')
    draw.line([start,end],fill='#dfad69',width=4)
    for (x,y),fill in [(start,'#dfad69'),(end,None)]:
        draw.ellipse((x-11,y-11,x+11,y+11),outline='#dfad69',fill=fill,width=3)
    try:
        with a.out.open('xb') as f: img.save(f,format='PNG')
    except OSError as exc: p.error(str(exc))
    print('Local only. Camera cone, solid start and outlined destination. Inspect before binding to a scene.')


if __name__ == '__main__': main()
