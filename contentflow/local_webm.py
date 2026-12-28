"""Convert the verified silent local AVI to a seekable VP8 WebM in-process.

Pillow's lossy WebP encoder produces independent VP8 keyframes. This bounded
adapter muxes those frames with millisecond timestamps; no subprocess, browser,
network client, sound, renderer rerun or provider configuration is involved.
"""
from __future__ import annotations

import argparse
import io
import json
import struct
import time
from pathlib import Path

from PIL import Image

from .local_preview import ROOT, sha, chunk


def ident(i):
    return i.to_bytes((i.bit_length()+7)//8, 'big')


def vint(n, width=None):
    width = width or next(w for w in range(1,9) if n < (1 << (7*w))-1)
    if not 0 <= n < (1 << (7*width))-1:
        raise ValueError('EBML size overflow')
    return (n | (1 << (7*width))).to_bytes(width,'big')


def element(i, data):
    return ident(i)+vint(len(data))+data


def uint(i, n, width=None):
    return element(i,n.to_bytes(width or max(1,(n.bit_length()+7)//8),'big'))


def string(i, s):
    return element(i,s.encode('utf-8'))


def timestamp(i, fps):
    return (i*1000 + fps//2)//fps


def avi_jpegs(path):
    with path.open('rb') as f:
        if f.read(4)!=b'RIFF' or struct.unpack('<I',f.read(4))[0]+8!=path.stat().st_size or f.read(4)!=b'AVI ':
            raise ValueError('Invalid source AVI')
        tag,n=struct.unpack('<4sI',f.read(8))
        if tag!=b'LIST' or f.read(4)!=b'hdrl': raise ValueError('Invalid AVI header')
        f.seek(n-4,1)
        tag,n=struct.unpack('<4sI',f.read(8)); end=f.tell()+n
        if tag!=b'LIST' or f.read(4)!=b'movi': raise ValueError('Missing source frames')
        while f.tell()<end:
            tag,n=struct.unpack('<4sI',f.read(8)); data=f.read(n)
            if tag!=b'00dc' or len(data)!=n: raise ValueError('Broken source frame')
            if n%2: f.read(1)
            yield data
        if f.tell()!=end: raise ValueError('AVI frame data size mismatch')


def encode_vp8(jpeg, size, quality):
    with Image.open(io.BytesIO(jpeg)) as source:
        im=source.convert('RGB')
        if im.size!=size: im=im.resize(size,Image.Resampling.LANCZOS)
        output=io.BytesIO(); im.save(output,format='WEBP',lossless=False,quality=quality,method=2)
    data=output.getvalue()
    if data[:4]!=b'RIFF' or data[8:12]!=b'WEBP': raise ValueError('Invalid WebP wrapper')
    pos=12
    while pos<len(data):
        tag,n=struct.unpack_from('<4sI',data,pos); pos+=8
        if tag==b'VP8 ':
            payload=data[pos:pos+n]
            if len(payload)!=n or payload[0]&1 or payload[3:6]!=b'\x9d\x01\x2a':
                raise ValueError('Expected independent VP8 keyframe')
            return payload
        pos+=n+(n%2)
    raise ValueError('Missing lossy VP8 payload')


def seek_head(positions):
    return element(0x114D9B74,b''.join(element(0x4DBB,element(0x53AB,ident(i))+uint(0x53AC,p,8)) for i,p in positions))


def write_webm(path, jpeg_frames, count, size, fps=30, quality=76):
    header=element(0x1A45DFA3,uint(0x4286,1)+uint(0x42F7,1)+uint(0x42F2,4)+uint(0x42F3,8)+string(0x4282,'webm')+uint(0x4287,2)+uint(0x4285,2))
    info=element(0x1549A966,uint(0x2AD7B1,1000000)+element(0x4489,struct.pack('>d',count*1000/fps))+string(0x4D80,'ContentFlow')+string(0x5741,'ContentFlow local VP8'))
    video=element(0xE0,uint(0xB0,size[0])+uint(0xBA,size[1])+uint(0x54B0,size[0])+uint(0x54BA,size[1]))
    tracks=element(0x1654AE6B,element(0xAE,uint(0xD7,1)+uint(0x73C5,1)+uint(0x83,1)+uint(0x9C,0)+uint(0x23E383,round(1e9/fps))+string(0x86,'V_VP8')+video))
    placeholder=seek_head([(0x1549A966,0),(0x1654AE6B,0),(0x1C53BB6B,0)])
    cues=[]; cluster=[]; base=0; last_jpeg=None; vp8=None; actual=0
    with path.open('xb') as f:
        f.write(header+ident(0x18538067)); segment_size=f.tell(); f.write(vint(0,8)); seg=f.tell()
        f.write(placeholder+info+tracks)
        def flush():
            if not cluster: return
            cues.append((base,f.tell()-seg))
            f.write(element(0x1F43B675,uint(0xE7,base)+b''.join(cluster)))
            cluster.clear()
        for i,jpeg in enumerate(jpeg_frames):
            if i>=count: raise ValueError('Too many frames')
            t=timestamp(i,fps)
            if i%fps==0:
                flush(); base=t
            if jpeg!=last_jpeg:
                vp8=encode_vp8(jpeg,size,quality); last_jpeg=jpeg
            cluster.append(element(0xA3,b'\x81'+struct.pack('>hB',t-base,0x80)+vp8))
            actual+=1
            if actual%300==0: print(f'VP8 frames: {actual}/{count}',flush=True)
        flush()
        if actual!=count: raise ValueError('Incomplete frame stream')
        cue_pos=f.tell()-seg
        f.write(element(0x1C53BB6B,b''.join(element(0xBB,uint(0xB3,t)+element(0xB7,uint(0xF7,1)+uint(0xF1,pos))) for t,pos in cues)))
        end=f.tell()
        seek=seek_head([(0x1549A966,len(placeholder)),(0x1654AE6B,len(placeholder)+len(info)),(0x1C53BB6B,cue_pos)])
        if len(seek)!=len(placeholder): raise ValueError('SeekHead size changed')
        f.seek(segment_size); f.write(vint(end-seg,8)); f.write(seek)
    return actual


def read_vint(f, is_id=False):
    start=f.read(1)
    if not start: raise EOFError('Truncated EBML')
    b=start[0]; width=1; mark=0x80
    while mark and not b&mark: width+=1; mark>>=1
    if not mark or width>(4 if is_id else 8): raise ValueError('Invalid EBML integer')
    remain=f.read(width-1)
    if len(remain)!=width-1: raise EOFError('Truncated EBML integer')
    return int.from_bytes(bytes([b if is_id else b&(mark-1)])+remain,'big')


def children(f,end):
    while f.tell()<end:
        i=read_vint(f,True); n=read_vint(f); start=f.tell()
        if start+n>end: raise ValueError('EBML child exceeds parent')
        yield i,start,n
        f.seek(start+n)
    if f.tell()!=end: raise ValueError('EBML boundary mismatch')


def validate_webm(path,count,size,fps):
    frame=0; decoded=0; last_payload=None; cue_positions=[]; cluster_positions=[]; expected_seek={}; actual_seek={}
    with path.open('rb') as f:
        top=list(children(f,path.stat().st_size))
        if [a[0] for a in top]!=[0x1A45DFA3,0x18538067]: raise ValueError('Bad WebM top-level structure')
        _,seg,n=top[1]; f.seek(seg)
        for i,start,length in children(f,seg+n):
            pos=start-seg-len(ident(i))-len(vint(length))
            if i in (0x1549A966,0x1654AE6B,0x1C53BB6B): actual_seek[i]=pos
            if i==0x114D9B74:
                for k,s,l in children(f,start+length):
                    if k!=0x4DBB: raise ValueError('Invalid SeekHead entry')
                    fields={j:f.read(n) for j,_,n in children(f,s+l)}
                    expected_seek[int.from_bytes(fields[0x53AB],'big')]=int.from_bytes(fields[0x53AC],'big')
            if i==0x1549A966:
                fields={k:f.read(l) for k,s,l in children(f,start+length)}
                if struct.unpack('>d',fields[0x4489])[0]!=count*1000/fps or int.from_bytes(fields[0x2AD7B1],'big')!=1000000: raise ValueError('Bad duration/scale')
            elif i==0x1654AE6B:
                entries=list(children(f,start+length))
                if len(entries)!=1 or entries[0][0]!=0xAE: raise ValueError('Expected one video track')
                _,s,l=entries[0]; f.seek(s); fields={k:f.read(n) for k,_,n in children(f,s+l)}
                if fields[0x86]!=b'V_VP8' or fields[0x83]!=b'\x01': raise ValueError('Wrong track or codec')
                v=io.BytesIO(fields[0xE0]); dims={k:int.from_bytes(v.read(n),'big') for k,_,n in children(v,len(fields[0xE0]))}
                if (dims[0xB0],dims[0xBA])!=size: raise ValueError('Track size mismatch')
            elif i==0x1F43B675:
                base=None
                for k,s,l in children(f,start+length):
                    if k==0xE7: base=int.from_bytes(f.read(l),'big')
                    elif k==0xA3:
                        if base is None: raise ValueError('Block without timecode')
                        data=f.read(l); t,flags=struct.unpack('>hB',data[1:4]); payload=data[4:]
                        if data[0]!=0x81 or flags!=0x80 or base+t!=timestamp(frame,fps): raise ValueError('Frame timeline mismatch')
                        # Every distinct encoded sample is decoded; repeated samples
                        # are checked byte-identical to the already decoded one.
                        if payload!=last_payload:
                            inner=b'WEBP'+chunk(b'VP8 ',payload)
                            wrapped=b'RIFF'+struct.pack('<I',len(inner))+inner
                            with Image.open(io.BytesIO(wrapped)) as im:
                                if im.size!=size: raise ValueError('VP8 frame dimensions mismatch')
                                im.load()
                            decoded+=1; last_payload=payload
                        frame+=1
                if base is None: raise ValueError('Cluster without timestamp')
                cluster_positions.append((base,pos))
            elif i==0x1C53BB6B:
                for k,s,l in children(f,start+length):
                    if k!=0xBB: raise ValueError('Invalid cue point')
                    fields={j:f.read(n) for j,_,n in children(f,s+l)}
                    inside=io.BytesIO(fields[0xB7]); track={j:int.from_bytes(inside.read(n),'big') for j,_,n in children(inside,len(fields[0xB7]))}
                    if track[0xF7]!=1: raise ValueError('Invalid cue track')
                    cue_positions.append((int.from_bytes(fields[0xB3],'big'),track[0xF1]))
    if frame!=count or cue_positions!=cluster_positions or expected_seek!=actual_seek or not decoded: raise ValueError('Frame/cue/seek mismatch')
    return {'frames_verified':frame,'distinct_consecutive_samples_decoded':decoded,'clusters':len(cluster_positions),'cues':len(cue_positions),'resolution':list(size),'fps':fps,'seconds':count/fps,'codec':'VP8','container':'WebM','audio_streams':0}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--source',type=Path,required=True); p.add_argument('--report',type=Path,required=True); p.add_argument('--output',type=Path,required=True); args=p.parse_args()
    start=time.perf_counter(); source=args.source.resolve(); out=args.output.resolve(); report=json.loads(args.report.read_text(encoding='utf-8'))
    if not source.is_relative_to((ROOT/'out').resolve()) or not out.is_relative_to((ROOT/'out').resolve()): raise ValueError('Only private local out/ paths allowed')
    if out.exists() or out.with_suffix('.partial.webm').exists(): raise ValueError('Output already exists')
    if sha(source)!=report['artifact_sha256'] or report['audio_streams'] or report['codec']!='MJPEG': raise ValueError('Source does not match verified silent preview')
    size=(720,1280); count=report['frames_decoded']; fps=report['fps']; partial=out.with_suffix('.partial.webm')
    write_webm(partial,avi_jpegs(source),count,size,fps)
    print('Validating WebM packets and timeline...',flush=True)
    result=validate_webm(partial,count,size,fps); partial.rename(out)
    result.update(source_sha256=report['artifact_sha256'],artifact_sha256=sha(out),bytes=out.stat().st_size,seconds_elapsed=round(time.perf_counter()-start,2),release_ready=False,editorial_approval=False)
    out.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8'); print(json.dumps(result),flush=True)


if __name__=='__main__': main()
