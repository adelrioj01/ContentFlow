import {Audio} from '@remotion/media';
import {
  AbsoluteFill,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import type {CSSProperties} from 'react';
import type {Scene, VideoProps} from './types';

const FONT = 'Arial, Helvetica, sans-serif';

const fitSize = (text: string, max = 104) => {
  if (text.length > 75) return Math.min(max, 64);
  if (text.length > 48) return Math.min(max, 76);
  if (text.length > 28) return Math.min(max, 90);
  return max;
};

const Background = ({accent, image}: Pick<Scene, 'accent' | 'image'>) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const drift = interpolate(frame, [0, 8 * fps], [-80, 120], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{overflow: 'hidden', background: '#090B10'}}>
      {image ? (
        <Img
          src={staticFile(image)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            opacity: 0.42,
            transform: `scale(1.13) translateY(${drift * 0.08}px)`,
          }}
        />
      ) : null}
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 76% 18%, ${accent}55 0, transparent 34%), linear-gradient(155deg, #15192388 0%, #07080cAA 65%)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: 720,
          height: 720,
          right: -310 + drift,
          top: 210,
          border: `3px solid ${accent}66`,
          borderRadius: '50%',
        }}
      />
    </AbsoluteFill>
  );
};

const Caption = ({text, accent, sceneDuration}: {text: string; accent: string; sceneDuration: number}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const words = text.trim().split(/\s+/);
  const index = Math.min(
    words.length - 1,
    Math.floor((frame / Math.max(1, sceneDuration)) * words.length),
  );
  const pageStart = Math.floor(index / 5) * 5;
  const page = words.slice(pageStart, pageStart + 5);
  const entrance = spring({frame: frame % Math.max(1, Math.round(fps * 0.8)), fps, config: {damping: 200}});

  return (
    <div
      style={{
        position: 'absolute',
        left: 76,
        right: 76,
        bottom: 265,
        textAlign: 'center',
        fontFamily: FONT,
        fontWeight: 900,
        fontSize: 67,
        lineHeight: 1.08,
        textTransform: 'uppercase',
        textShadow: '0 6px 22px #000',
        transform: `scale(${0.96 + entrance * 0.04})`,
      }}
    >
      {page.map((word, wordIndex) => {
        const absoluteIndex = pageStart + wordIndex;
        return (
          <span key={`${absoluteIndex}-${word}`} style={{color: absoluteIndex === index ? accent : '#fff'}}>
            {word}{' '}
          </span>
        );
      })}
    </div>
  );
};

const SceneCard = ({scene, index, total, sceneDuration, brandName, brandTagline}: {scene: Scene; index: number; total: number; sceneDuration: number; brandName: string; brandTagline: string}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 18, stiffness: 170}});
  const exit = interpolate(frame, [sceneDuration - 0.35 * fps, sceneDuration], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const contentStyle: CSSProperties = {
    opacity: exit,
    transform: `translateY(${(1 - enter) * 95}px) scale(${0.93 + enter * 0.07})`,
  };

  return (
    <AbsoluteFill>
      <Background accent={scene.accent} image={scene.image} />
      <div style={{position: 'absolute', top: 0, left: 0, height: 10, width: `${((index + frame / sceneDuration) / total) * 100}%`, background: scene.accent}} />
      <div style={{position: 'absolute', top: 94, left: 76, right: 76, display: 'flex', justifyContent: 'space-between', fontFamily: FONT}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 18}}>
          <div style={{padding: '10px 18px', borderRadius: 12, background: scene.accent, color: '#080A0E', fontSize: 27, fontWeight: 950}}>{brandName}</div>
          <div style={{fontSize: 24, fontWeight: 800, color: '#ffffffb8'}}>{brandTagline}</div>
        </div>
        <div style={{fontSize: 27, color: '#ffffffaa'}}>{String(index + 1).padStart(2, '0')} / {String(total).padStart(2, '0')}</div>
      </div>
      <div style={{position: 'absolute', right: 54, top: 185, fontFamily: FONT, fontSize: 330, fontWeight: 950, lineHeight: 1, color: `${scene.accent}18`}}>{index + 1}</div>
      <div style={{position: 'absolute', top: 350, left: 76, right: 76, ...contentStyle}}>
        <div style={{fontFamily: FONT, fontWeight: 950, fontSize: fitSize(scene.title), lineHeight: 0.94, letterSpacing: -4, color: '#fff'}}>
          {scene.title}
        </div>
        <div style={{width: 170, height: 12, marginTop: 46, marginBottom: 44, borderRadius: 20, background: scene.accent}} />
        <div style={{fontFamily: FONT, fontSize: 46, lineHeight: 1.28, fontWeight: 600, color: '#E9EDF5'}}>{scene.body}</div>
      </div>
      <Caption text={scene.caption ?? `${scene.title} ${scene.body}`} accent={scene.accent} sceneDuration={sceneDuration} />
    </AbsoluteFill>
  );
};

const StoryCaption = ({scene, sceneDuration}: {scene: Scene; sceneDuration: number}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (!scene.caption) return null;

  const words = scene.caption.trim().split(/\s+/);
  const index = scene.wordTimings
    ? scene.wordTimings.findIndex((mark) => frame / fps >= mark.start && frame / fps < mark.end)
    : Math.min(words.length - 1, Math.floor(frame / Math.max(1, sceneDuration) * words.length));
  if (index < 0) return null;
  const groupSize = scene.captionWords ?? 2;
  const start = Math.floor(index / groupSize) * groupSize;
  const group = words.slice(start, start + groupSize);

  return (
    <div style={{position: 'absolute', top: `${(scene.captionY ?? 0.72) * 100}%`, transform: 'translateY(-50%)', left: 64, right: 64, display: 'flex', justifyContent: 'center', fontFamily: FONT, fontSize: fitSize(group.join(' '), 72), lineHeight: 1.15, fontWeight: 800, textAlign: 'center'}}>
      <div style={{display: 'inline-flex', gap: 8, maxWidth: '100%', background: '#171729', padding: '7px 18px', borderRadius: 16}}>
        {group.map((word, i) => <span key={start + i} style={{background: start + i === index ? '#ffe6a6' : 'transparent', color: start + i === index ? '#171729' : '#fff', borderRadius: 10, padding: '2px 6px', overflowWrap: 'anywhere'}}>{word}</span>)}
      </div>
    </div>
  );
};

// Match the caption's active word, using real alignment when available and
// proportional words otherwise. A reveal persists through pauses.
const cueFrame = (scene: Scene, word: number | undefined, sceneDuration: number, fps: number) => {
  if (word === undefined) return 0;
  const words = scene.caption?.trim().split(/\s+/).length ?? 0;
  const mark = scene.wordTimings?.[word - 1];
  const start = mark ? mark.start * fps : (word - 1) * sceneDuration / Math.max(1, words);
  return Math.max(0, Math.min(sceneDuration - 1, Math.ceil(start - 1e-9)));
};

const BoundGraphic = ({graphic, scene, sceneDuration, progress}: {graphic: NonNullable<Scene['graphic']>; scene: Scene; sceneDuration: number; progress: number}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const {kind, labels, count} = graphic;
  const dark = '#203b48';
  const cream = '#fff2d6';
  const countStart = cueFrame(scene, graphic.countRevealAtWord, sceneDuration, fps);
  const countStep = Math.max(1, Math.floor((sceneDuration - countStart) * 0.72 / count));
  // Old plans without an explicit count cue retain their immediate first card.
  const visible = graphic.countRevealAtWord === undefined
    ? Math.min(count, 1 + Math.floor(progress * count * 1.25))
    : frame < countStart ? 0 : frame >= sceneDuration - 1 ? count : Math.min(count, 1 + Math.floor((frame - countStart) / countStep));
  const rowVisible = (cue: number | undefined) => frame >= cueFrame(scene, cue, sceneDuration, fps);
  const narrow = graphic.width < 0.50;
  const singleHero = kind === 'ledger' && labels.length === 1 && graphic.width > 0.65 && graphic.height >= 0.22;
  const showBoard = kind !== 'ledger' || labels.length === 0 || labels.some((row) => rowVisible(row.revealAtWord));
  const card: CSSProperties = {background: cream, color: dark, border: '4px solid #9c806d', borderRadius: 20,
    boxShadow: '0 12px 0 #18252b55', padding: '16px 20px', boxSizing: 'border-box'};
  // Hidden rows keep their geometry reserved, so a new number never pushes
  // other panels around. Neither its label nor its value is visible early.
  const labelRows = labels.map((item, i) => <div key={i} style={{display: 'flex', alignItems: narrow ? 'flex-start' : 'center',
    flexDirection: narrow || singleHero ? 'column' : 'row', justifyContent: 'space-between', gap: narrow ? 2 : 12,
    padding: singleHero ? '22px 18px' : '10px 12px', background: i % 2 ? '#f5e1bd' : '#d8e9df', visibility: rowVisible(item.revealAtWord) ? 'visible' : 'hidden',
    borderRadius: 10, color: dark, minWidth: 0}}>
    <span style={{fontSize: singleHero ? 42 : narrow ? 26 : 36, fontWeight: 800, textTransform: 'uppercase', whiteSpace: 'normal'}}>{item.label}</span>
    <span style={{fontSize: singleHero ? (item.value.length > 10 ? 76 : 126) : item.value.length > 10 ? (narrow ? 29 : 47) : (narrow ? 42 : 68), fontWeight: 900, whiteSpace: 'nowrap'}}>{item.value}</span>
  </div>);
  const labelsPanel = labelRows.length ? <div style={{display: 'flex', flexDirection: 'column', gap: 7, flexShrink: 0}}>{labelRows}</div> : null;
  const installment = labels.find((row) => row.label === 'Per installment' && rowVisible(row.revealAtWord));
  const blockEntrance = (i: number) => {
    if (frame >= sceneDuration - 1) return 1;
    const start = graphic.countRevealAtWord === undefined ? i * sceneDuration / (count * 1.25) : countStart + i * countStep;
    const time = Math.max(0, Math.min(1, (frame - start) / Math.max(1, Math.min(10, countStep))));
    return 1 - (1 - time) ** 3;
  };
  return <div style={{position: 'absolute', left: graphic.x * 100 + '%', top: graphic.y * 100 + '%',
    width: graphic.width * 100 + '%', height: graphic.height * 100 + '%', boxSizing: 'border-box',
    fontFamily: FONT, display: 'flex', flexDirection: 'column', justifyContent: 'center', overflow: 'hidden', visibility:showBoard?'visible':'hidden'}}>
    {kind === 'phone' ? <div style={{height: '100%', background: dark, border: '12px solid #18212c', boxSizing: 'border-box',
      borderRadius: 46, boxShadow: '0 14px 0 #251e2f66', padding: '19px 14px', display: 'flex', flexDirection: 'column', gap: 13}}>
      <div style={{alignSelf: 'center', width: 82, height: 13, borderRadius: 10, background: '#0e1722'}}/>
      <div style={{fontSize: 27, color: '#edf3e6', letterSpacing: 0.5, fontWeight: 800, textAlign: 'center'}}>NOTIFICATIONS</div>
      {Array.from({length: visible}, (_, i) => <div key={i} style={{...card, padding: 10, display: 'flex', gap: 11,
        alignItems: 'center', minHeight: 79, flexShrink: 0}}>
        <div style={{width: 49, height: 49, borderRadius: 12, background: i === 2 ? '#bd6555' : '#4b827c',
          color: cream, fontSize: 37, fontWeight: 900, display: 'grid', placeItems: 'center'}}>!</div>
        <div style={{flex: 1, display: 'flex', flexDirection: 'column', gap: 10}}>
          <div style={{height: 12, background: '#476170', width: '74%', borderRadius: 6}}/>
          <div style={{height: 9, background: '#a4ada8', width: '52%', borderRadius: 5}}/>
        </div>
      </div>)}
      {labelsPanel}
    </div> : kind === 'receipts' ? <div style={{...card,height: '100%', background: '#e5c7a2', display: 'flex', flexDirection: 'column',
      gap: 9, padding: 15}}>
      {/* An intentional document inset, not unanchored cards in the room. */}
      <div style={{position: 'relative', flex: 1, minHeight: 100, overflow: 'hidden'}}>
        {Array.from({length: visible}, (_, i) => <div key={i} style={{...card, position: 'absolute',
          width: '79%', height: '69%', top: `${5 + i * 8}%`, left: `${5 + i * 6}%`, transform: `translateY(${(1-blockEntrance(i))*36}px) rotate(${-5+i*5}deg)`,
          padding: 15}}>
          <div style={{fontWeight: 900, fontSize: 28}}>RECEIPT</div>
          {[80,56,70].map((w,j)=><div key={j} style={{marginTop: 13, height: 9, background: '#ad9b7d', width: w+'%', borderRadius: 3}}/>)}
        </div>)}
      </div>
      {labelsPanel}
    </div>: kind === 'calendar' ? <div style={{...card, height:'100%', display:'flex',flexDirection:'column', gap:9}}>
      <div style={{background:'#81534d',color:cream,padding:12,fontSize:32,fontWeight:900,textAlign:'center'}}>MONTH</div>
      <div style={{flex:1,display:'grid',gridTemplateColumns:'repeat(7, 1fr)',gridTemplateRows:'repeat(4, 1fr)',gap:7, minHeight: 100, position:'relative'}}>
        {Array.from({length:28},(_,i)=><div key={i} style={{border:'2px solid #c0ae91',borderRadius:7,background:'#f5e5c7'}}/>)}
        {/* Single abstract slot, without implying a particular calendar date. */}
        <div style={{position:'absolute', left:'29%',right:'29%',top:'26%',bottom:'24%',background:'#d4e5d7',
          border:'3px solid #4b827c',borderRadius:10,display:'flex',flexDirection:'column',gap:6,padding:'12px 20px',justifyContent:'center'}}>
          {Array.from({length:visible},(_,j)=><div key={j} style={{flex:1,maxHeight:42,transform:`translateY(${-(1-blockEntrance(j))*45}px)`,borderRadius:5,background:'#bf6b56',border:'3px solid #874b42'}}/>)}
        </div>
      </div>
      {labelsPanel}
    </div> : kind === 'stack' || kind === 'bricks' ? <div style={{...card,height:'100%',display:'flex',flexDirection:'column',gap:14}}>
      <div style={{background:kind==='bricks'?'#81534d':'#3e6d6c',color:cream,padding:12,fontSize:32,fontWeight:900,textAlign:'center'}}>{kind==='bricks'?'MONTH':'PAYMENTS'}</div>
      <div style={{flex:1,minHeight:140,border:'3px solid #c0ae91',background:'#ecd8b5',borderRadius:14,overflow:'hidden',
        display:'flex',flexDirection:'column-reverse',justifyContent:'flex-start',alignItems:'center',gap:7,padding:'14px 16px'}}>
        {Array.from({length:visible},(_,i)=><div key={i} style={{width:kind==='bricks'?'67%':'78%',height:'26%',minHeight:45,flexShrink:0,
          display:'flex',alignItems:'center',justifyContent:'center',fontSize:52,fontWeight:900,color:cream,
          background:kind==='bricks'?'#b65d48':'#417b7a',border:kind==='bricks'?'4px solid #763d31':'4px solid #315958',
          borderTopColor:kind==='bricks'?'#e49571':'#76b8af',borderRadius:7,boxShadow:'0 7px 0 #765b4155',
          transform:`translateY(${-(1-blockEntrance(i))*68}px)`}}>{kind==='stack' && installment ? installment.value : null}</div>)}
      </div>
      {labelsPanel}
    </div> : <div style={{...card, height:'100%', display:'flex', flexDirection:'column', justifyContent:'center', gap:8}}>
      {labelRows.length ? labelRows : <div style={{display:'flex',gap:15,justifyContent:'center',alignItems:'flex-end',height:'85%'}}>
        {Array.from({length:visible},(_,i)=><div key={i} style={{background:'#4b827c',width:'26%',height:'72%',borderRadius:12,
          border:'3px solid #355b56'}}/>)}
      </div>}
    </div>}
  </div>;
};

const StoryScene = ({scene, sceneDuration}: {scene: Scene; sceneDuration: number}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, sceneDuration - 1)));
  return (
    <AbsoluteFill style={{overflow: 'hidden', background: '#161820'}}>
      {scene.image ? <Img src={staticFile(scene.image)} style={{width: '100%', height: '100%', objectFit: 'cover', imageRendering: 'pixelated'}} /> : null}
      {scene.layers?.map((layer, index) => {
        const x = layer.x + ((layer.endX ?? layer.x) - layer.x) * progress;
        const y = layer.y + ((layer.endY ?? layer.y) - layer.y) * progress;
        const portrait = layer.presentation === 'portrait';
        const shown = frame >= cueFrame(scene, layer.revealAtWord, sceneDuration, fps);
        return <div key={`${index}-${layer.image}`} style={{position:'absolute',left:`${x*100}%`,top:`${y*100}%`,width:`${layer.width*100}%`,height:`${layer.height*100}%`,
          visibility:shown?'visible':'hidden',overflow:portrait?'hidden':'visible',boxSizing:'border-box',
          ...(portrait ? {background:'linear-gradient(145deg,#8b604b,#4e3935)',border:'7px solid #f1d7ad',borderRadius:24,boxShadow:'0 12px 0 #201c1a55'} : {})}}>
          {layer.contactShadow !== undefined ? <div style={{position:'absolute',left:'20%',width:'60%',top:`${layer.contactShadow*100}%`,height:'4%',minHeight:10,
            transform:'translateY(-50%)',borderRadius:'50%',background:'#201a1770',filter:'blur(6px)'}}/>:null}
          <Img src={staticFile(layer.image)} style={{position:'absolute',left:0,width:'100%',height:'100%',objectFit:'contain',imageRendering:'pixelated',
            ...(portrait ? {bottom:'-8%',objectPosition:'center bottom',transform:`scale(${1 + progress*.045})`,transformOrigin:'center bottom'}: {top:0})}}/>
        </div>;
      })}
      {scene.graphic ? <BoundGraphic graphic={scene.graphic} scene={scene} sceneDuration={sceneDuration} progress={progress}/> : null}
      <StoryCaption scene={scene} sceneDuration={sceneDuration} />
    </AbsoluteFill>
  );
};

const FollowButton = ({cta}: {cta: NonNullable<VideoProps['followCta']>}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const time = frame / fps;
  const entrance = Math.min(1, time / 0.26);
  const pulse = Math.max(0, 1 - Math.abs(time - cta.confirmAfterSeconds) / 0.12);
  const scale = 0.86 + 0.14 * (1 - (1 - entrance) ** 3) - 0.045 * pulse;
  const confirmed = time >= cta.confirmAfterSeconds;
  return (
    <AbsoluteFill>
      {cta.audio ? <Audio src={staticFile(cta.audio)} volume={cta.audioVolume} /> : null}
      <div style={{position: 'absolute', left: '50%', bottom: 146, transform: `translateX(-50%) scale(${scale})`, opacity: Math.min(1, time / 0.13), minWidth: 430, minHeight: 98, maxWidth: 880, background: confirmed ? '#2b5249' : '#fbe6b7', color: confirmed ? '#effff3' : '#1a2b34', border: `3px solid ${confirmed ? '#a0dfbe' : '#fff7d7'}`, borderRadius: 64, padding: '12px 34px', boxShadow: '0 10px 24px #10192388', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 24, fontFamily: FONT, fontSize: 53, fontWeight: 800}}>
        <span aria-hidden style={{fontWeight: 900, fontSize: 57, lineHeight: 1}}>{confirmed ? '✓' : '+'}</span>
        <span>{confirmed ? cta.confirmedLabel : cta.label}</span>
      </div>
    </AbsoluteFill>
  );
};

export const SocialVideo = (props: VideoProps) => {
  const {fps} = useVideoConfig();
  let cursor = 0;
  const ctaFrames = props.followCta ? Math.max(1, Math.round(props.followCta.durationSeconds * fps)) : 0;
  const totalFrames = props.scenes.reduce((total, scene) => total + Math.round(scene.durationSeconds * fps), 0);

  return (
    <AbsoluteFill style={{background: '#090B10'}}>
      {props.scenes.map((scene, index) => {
        const duration = Math.round(scene.durationSeconds * fps);
        const start = cursor;
        cursor += duration;
        return (
          <Sequence key={`${index}-${scene.title}`} from={start} durationInFrames={duration} premountFor={fps}>
            {scene.layout === 'story' ? <StoryScene scene={scene} sceneDuration={duration} /> : <SceneCard scene={scene} index={index} total={props.scenes.length} sceneDuration={duration} brandName={props.brandName} brandTagline={props.brandTagline} />}
          </Sequence>
        );
      })}
      {props.voiceover ? (
        <Audio src={staticFile(props.voiceover)} volume={props.voiceVolume} />
      ) : null}
      {props.music ? (
        <Audio src={staticFile(props.music)} loop volume={props.musicVolume} />
      ) : null}
      {props.followCta ? (
        <Sequence from={totalFrames - ctaFrames} durationInFrames={ctaFrames}>
          <FollowButton cta={props.followCta} />
        </Sequence>
      ) : (
        <div style={{position: 'absolute', left: 76, right: 76, bottom: 94, display: 'flex', justifyContent: 'space-between', fontFamily: FONT, fontSize: 28, fontWeight: 800, color: '#fff'}}>
          <span>{props.handle}</span>
          <span>{props.callToAction}</span>
        </div>
      )}
    </AbsoluteFill>
  );
};
