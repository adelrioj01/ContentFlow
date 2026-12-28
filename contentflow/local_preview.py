"""Bounded, local-only silent story preview using Pillow and compact VP8 WebM.

No browser, subprocess, provider, or networking code. Not a Remotion-equivalent
renderer, release artifact, or substitute for the Remotion benchmark.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import struct
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

W, H, FPS = 1080, 1920, 30
ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda: f.read(1024 * 1024), b''):
            h.update(data)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def frames(seconds):
    return math.floor(seconds * FPS + .5)


def cue_frame(scene, word, count):
    if word is None:
        return 0
    marks = scene.get('wordTimings')
    start = marks[word-1]['start'] * FPS if marks else (word-1) * count / len(scene['caption'].split())
    return max(0, min(count - 1, math.ceil(start - 1e-9)))


def word_index(scene, frame, count):
    words = scene['caption'].split()
    if scene.get('wordTimings'):
        return next((i for i, t in enumerate(scene['wordTimings']) if t['start'] <= frame/FPS < t['end']), -1)
    return min(len(words)-1, frame * len(words) // count)


def verify_inputs(props_path, report_path, approved_script_path, public):
    props, report = read(props_path), read(report_path)
    if sha(props_path) != report['props_sha256']:
        raise ValueError('Frozen props hash mismatch')
    approved = read(approved_script_path)['narration']
    if hashlib.sha256(approved.encode()).hexdigest() != report['approved_narration_sha256'] or approved.split() != props['narration'].split():
        raise ValueError('Narration hash mismatch')
    if props.get('voiceover') or props.get('music') or (props.get('followCta') or {}).get('audio'):
        raise ValueError('Silent preview does not accept audio')
    scenes = props['scenes']
    if ' '.join(s['caption'] for s in scenes).split() != props['narration'].split():
        raise ValueError('Captions differ from approved narration')
    paths = set()
    for s in scenes:
        if s.get('layout') != 'story' or s.get('graphic'):
            raise ValueError('Only image-layer story scenes are supported')
        if s.get('image'):
            paths.add(s['image'])
        for layer in s.get('layers', []):
            if layer.get('presentation'):
                raise ValueError('Framed portraits are not supported')
            paths.add(layer['image'])
    approved_paths = {k for k, v in report['assets'].items() if v['referenced']}
    if paths != approved_paths:
        raise ValueError('Asset inventory mismatch')
    for ref in paths:
        p = (public / ref).resolve()
        if not p.is_relative_to(public.resolve()) or sha(p) != report['assets'][ref]['sha256']:
            raise ValueError('Asset missing or hash mismatch')
    count = sum(frames(s['durationSeconds']) for s in scenes)
    if not 0 < count <= 5400 or count != report['frames'] or report['resolution'] != [W, H] or report['fps'] != FPS:
        raise ValueError('Frame or resolution mismatch')
    return props, count


class StoryPreview:
    def __init__(self, public, font):
        self.public = public
        self.font_path = font

    @lru_cache(maxsize=64)
    def source(self, name):
        with Image.open(self.public / name) as im:
            return im.convert('RGBA')

    @lru_cache(maxsize=24)
    def background(self, name):
        if not name:
            return Image.new('RGBA', (W, H), '#161820')
        return ImageOps.fit(self.source(name), (W,H), method=Image.Resampling.NEAREST)

    @lru_cache(maxsize=120)
    def sprite(self, name, w, h):
        return ImageOps.contain(self.source(name), (w,h), method=Image.Resampling.NEAREST)

    @lru_cache(maxsize=12)
    def font(self, size):
        return ImageFont.truetype(str(self.font_path), size)

    @lru_cache(maxsize=32)
    def shadow(self, w, h):
        sw, sh = max(1, round(w*.6)), max(10, round(h*.04))
        im = Image.new('RGBA', (sw+24, sh+24))
        ImageDraw.Draw(im).ellipse((12,12,sw+12,sh+12), fill=(32,26,23,112))
        return im.filter(ImageFilter.GaussianBlur(6))

    def caption(self, canvas, scene, index):
        if index < 0:
            return
        words = scene['caption'].split()
        n = scene.get('captionWords', 2)
        start = index//n*n
        group = words[start:start+n]
        size = 72 if len(' '.join(group)) <= 48 else 64
        while True:
            font = self.font(size)
            widths = [math.ceil(font.getlength(w))+12 for w in group]
            width = sum(widths)+8*(len(group)-1)+36
            if width <= W-128 or size <= 24:
                break
            size -= 2
        d = ImageDraw.Draw(canvas)
        ascent, descent = font.getmetrics()
        height = round(size*1.15)+18
        x, y = (W-width)//2, round(H*scene.get('captionY', .72)-height/2)
        d.rounded_rectangle((x,y,x+width,y+height),radius=16,fill='#171729')
        x += 18
        for i, (word, ww) in enumerate(zip(group,widths)):
            active = start+i == index
            if active:
                d.rounded_rectangle((x,y+7,x+ww,y+height-7),radius=10,fill='#ffe6a6')
            d.text((x+ww/2,y+height/2),word,font=font,anchor='mm',fill='#171729' if active else 'white')
            x += ww+8

    def cta(self, canvas, cta, global_frame, total):
        if not cta:
            return
        local = global_frame-(total-frames(cta['durationSeconds']))
        if local < 0:
            return
        t = local/FPS
        confirmed = t >= cta['confirmAfterSeconds']
        entrance = min(1,t/.26)
        pulse = max(0,1-abs(t-cta['confirmAfterSeconds'])/.12)
        scale = .86+.14*(1-(1-entrance)**3)-.045*pulse
        tile = Image.new('RGBA',(580,130))
        d = ImageDraw.Draw(tile)
        text = ('V   '+cta['confirmedLabel']) if confirmed else ('+   '+cta['label'])
        font = self.font(53)
        width = max(430,math.ceil(font.getlength(text))+72)
        d.rounded_rectangle((0,0,width-1,121),radius=60,fill='#2b5249' if confirmed else '#fbe6b7',outline='#a0dfbe' if confirmed else '#fff7d7',width=3)
        d.text((width/2,60),text,font=font,anchor='mm',fill='#effff3' if confirmed else '#1a2b34')
        tile = tile.crop((0,0,width,122)).resize((round(width*scale),round(122*scale)),Image.Resampling.LANCZOS)
        tile.putalpha(tile.getchannel('A').point(lambda a: round(a*min(1,t/.13))))
        canvas.alpha_composite(tile,((W-tile.width)//2,H-146-tile.height))

    def render(self, scene, frame, count, global_frame, total, cta):
        canvas = self.background(scene.get('image')).copy()
        progress = frame/max(1,count-1)
        for layer in scene.get('layers', []):
            if frame < cue_frame(scene,layer.get('revealAtWord'),count):
                continue
            x = round(W*(layer['x']+(layer.get('endX',layer['x'])-layer['x'])*progress))
            y = round(H*(layer['y']+(layer.get('endY',layer['y'])-layer['y'])*progress))
            w,h = round(W*layer['width']),round(H*layer['height'])
            if 'contactShadow' in layer:
                shadow = self.shadow(w,h)
                canvas.alpha_composite(shadow,(x+(w-shadow.width)//2,y+round(h*layer['contactShadow'])-shadow.height//2))
            im = self.sprite(layer['image'],w,h)
            canvas.alpha_composite(im,(x+(w-im.width)//2,y+(h-im.height)//2))
        self.caption(canvas,scene,word_index(scene,frame,count))
        self.cta(canvas,cta,global_frame,total)
        return canvas.convert('RGB')


def chunk(tag, data):
    return tag+struct.pack('<I',len(data))+data+(b'\0' if len(data)%2 else b'')


def list_chunk(tag, data):
    return chunk(b'LIST',tag+data)


class MjpegAvi:
    """RIFF AVI with one MJPG video stream, one independently coded JPEG/frame."""
    def __init__(self, file, count, width=W, height=H, fps=FPS):
        self.f, self.count, self.idx = file, count, []
        self.w,self.h,self.fps = width,height,fps
        avih = struct.pack('<14I',round(1e6/fps),0,0,0x10,count,0,1,0,width,height,0,0,0,0)
        strh = struct.pack('<4s4sIHH8I4h',b'vids',b'MJPG',0,0,0,0,1,fps,0,count,0,0xffffffff,0,0,0,width,height)
        strf = struct.pack('<IiiHH4sIiiII',40,width,height,1,24,b'MJPG',width*height*3,0,0,0,0)
        file.write(b'RIFF\0\0\0\0AVI '+list_chunk(b'hdrl',chunk(b'avih',avih)+list_chunk(b'strl',chunk(b'strh',strh)+chunk(b'strf',strf))))
        self.movi = file.tell()
        file.write(b'LIST\0\0\0\0movi')

    def add(self, jpeg):
        offset = self.f.tell()-self.movi-8
        self.f.write(chunk(b'00dc',jpeg))
        self.idx.append((offset,len(jpeg)))

    def finish(self):
        if len(self.idx) != self.count:
            raise ValueError('Incomplete AVI')
        movi_end = self.f.tell()
        self.f.write(chunk(b'idx1',b''.join(struct.pack('<4sIII',b'00dc',0x10,o,n) for o,n in self.idx)))
        end = self.f.tell()
        self.f.seek(self.movi+4); self.f.write(struct.pack('<I',movi_end-self.movi-8))
        self.f.seek(4); self.f.write(struct.pack('<I',end-8))
        self.f.seek(end)


def validate_avi(path, expected, width=W, height=H, fps=FPS):
    """Parse the written container, check the index, and decode every JPEG."""
    with path.open('rb') as f:
        def header():
            tag, n = struct.unpack('<4sI',f.read(8))
            return tag,n
        tag,n = header()
        if tag!=b'RIFF' or n+8!=path.stat().st_size or f.read(4)!=b'AVI ':
            raise ValueError('Bad AVI header')
        tag,n = header()
        hdrl=f.read(n)
        if tag!=b'LIST' or hdrl[:4]!=b'hdrl' or hdrl[4:8]!=b'avih':
            raise ValueError('Bad AVI metadata')
        a=struct.unpack('<14I',hdrl[12:68])
        if (a[0],a[4],a[6],a[8],a[9]) != (round(1e6/fps),expected,1,width,height):
            raise ValueError('AVI metadata mismatch')
        # Verify stream type, codec and rational frame rate independently.
        pos=hdrl.index(b'strh')+8
        s=struct.unpack('<4s4sIHH8I4h',hdrl[pos:pos+56])
        if s[:2]!=(b'vids',b'MJPG') or (s[6],s[7],s[9])!=(1,fps,expected):
            raise ValueError('AVI stream mismatch')
        base=f.tell(); tag,n=header(); end=base+8+n
        if tag!=b'LIST' or f.read(4)!=b'movi':
            raise ValueError('Missing video data')
        actual=[]
        while f.tell()<end:
            off=f.tell()-base-8; tag,n=header()
            if tag!=b'00dc': raise ValueError('Unexpected stream chunk')
            data=f.read(n)
            if len(data)!=n: raise ValueError('Truncated JPEG')
            with Image.open(io.BytesIO(data)) as im:
                if im.format!='JPEG' or im.size!=(width,height): raise ValueError('Frame shape/codec mismatch')
                im.load()
            if n%2: f.read(1)
            actual.append((off,n))
        if f.tell()!=end or len(actual)!=expected: raise ValueError('Frame count mismatch')
        tag,n=header(); index=f.read(n)
        if tag!=b'idx1' or n!=16*expected: raise ValueError('Bad AVI index')
        for record, (offset,size) in zip(struct.iter_unpack('<4sIII',index),actual):
            if record!=(b'00dc',0x10,offset,size): raise ValueError('Index mismatch')
        if f.read(1): raise ValueError('Unexpected trailing data')
    return {'frames_decoded':len(actual),'resolution':[width,height],'fps':fps,'seconds':len(actual)/fps,'audio_streams':0,'codec':'MJPEG','container':'AVI'}


def story_jpegs(preview, props, total, thumbs):
    """Stream composed frames in memory; no intermediate video on disk."""
    cursor=0; cta=props.get('followCta')
    for i,scene in enumerate(props['scenes']):
        count=frames(scene['durationSeconds']); last_key=None; jpg=None
        moving=any('endX' in l or 'endY' in l for l in scene.get('layers',[]))
        for frame in range(count):
            active_cta=cta and cursor+frame>=total-frames(cta['durationSeconds'])
            key=(frame if moving or active_cta else None,word_index(scene,frame,count),tuple(frame>=cue_frame(scene,l.get('revealAtWord'),count) for l in scene.get('layers',[])))
            if key!=last_key or frame==count//2:
                im=preview.render(scene,frame,count,cursor+frame,total,cta)
                if frame==count//2:
                    thumbs.append(im.resize((216,384),Image.Resampling.LANCZOS))
                buf=io.BytesIO(); im.save(buf,format='JPEG',quality=84,subsampling=0); jpg=buf.getvalue(); last_key=key
            yield jpg
        cursor+=count
        print(f'Shot {i+1}/{len(props["scenes"])}: {cursor}/{total} frames',flush=True)


def encode_preview(out, samples, total, output_format='webm'):
    """Default compact derivative; full-sized AVI requires explicit legacy opt-in."""
    if output_format=='webm':
        from .local_webm import write_webm, validate_webm
        partial=out/'silent-preview.partial.webm'; final=out/'silent-preview.webm'
        write_webm(partial,samples,total,(720,1280),FPS)
        checks=validate_webm(partial,total,(720,1280),FPS)
        renderer='pillow-vp8-webm-v1'
    elif output_format=='avi':
        partial=out/'silent-preview.partial.avi'; final=out/'silent-preview.avi'
        with partial.open('xb') as f:
            avi=MjpegAvi(f,total)
            for jpg in samples: avi.add(jpg)
            avi.finish()
        checks=validate_avi(partial,total)
        renderer='pillow-mjpeg-avi-v1'
    else: raise ValueError('Unknown preview format')
    partial.rename(final)
    return final,renderer,checks


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--props',type=Path,required=True); p.add_argument('--preflight',type=Path,required=True)
    p.add_argument('--approved-script',type=Path,required=True)
    p.add_argument('--output-dir',type=Path,required=True); p.add_argument('--font',type=Path,required=True)
    p.add_argument('--format',choices=('webm','avi'),default='webm',help='Compact WebM by default; AVI only for explicit legacy diagnostics')
    args=p.parse_args()
    start=time.perf_counter()
    props,total=verify_inputs(args.props,args.preflight,args.approved_script,ROOT/'public')
    out=args.output_dir.resolve()
    if not out.is_relative_to((ROOT/'out').resolve()): raise ValueError('Output must remain inside local out/')
    out.mkdir(parents=True,exist_ok=False)
    preview=StoryPreview(ROOT/'public',args.font)
    thumbs=[]
    final,renderer,checks=encode_preview(out,story_jpegs(preview,props,total,thumbs),total,args.format)
    sheet=Image.new('RGB',(216*5,410*math.ceil(len(thumbs)/5)), '#202020')
    d=ImageDraw.Draw(sheet)
    for i,im in enumerate(thumbs):
        x,y=(i%5)*216,(i//5)*410; sheet.paste(im,(x,y)); d.text((x+8,y+389),str(i+1),fill='white')
    sheet.save(out/'review-contact-sheet.jpg',quality=88)
    result={'status':'local_preview_decoded','renderer':renderer,'remotion_equivalence':False,'editorial_approval':False,'release_ready':False,'props_sha256':sha(args.props),'artifact_sha256':sha(final),'bytes':final.stat().st_size,'shots':len(thumbs),'provider_calls':0,'incremental_api_cost_usd':0,'elapsed_seconds':round(time.perf_counter()-start,2),**checks}
    (out/'preview-report.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    main()
