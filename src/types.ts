import {z} from 'zod';

const unit = z.number().min(0).max(1);
const size = z.number().gt(0).max(1);
const localAsset = z.string().trim().min(1).refine((value) =>
  !value.startsWith('/') && !/[\\:]/.test(value) && !value.split('/').includes('..'),
  'Asset must be a relative path inside public/');

const storyLayerSchema = z.object({
  image: localAsset,
  x: unit,
  y: unit,
  width: size,
  height: size,
  endX: unit.optional(),
  endY: unit.optional(),
  presentation: z.literal('portrait').optional(),
  contactShadow: unit.optional(),
  revealAtWord: z.number().int().min(1).optional(),
}).refine((layer) =>
  Math.max(layer.x, layer.endX ?? layer.x) + layer.width <= 1 + 1e-9 &&
  Math.max(layer.y, layer.endY ?? layer.y) + layer.height <= 1 + 1e-9,
  'Story layers must fit inside the frame at both ends of a move')
  .refine((layer) => !(layer.presentation && layer.contactShadow !== undefined), 'A framed portrait is not a grounded stage object');

const wordTimingSchema = z.object({
  word: z.string().trim().min(1).refine((word) => word.split(/\s+/).length === 1),
  start: z.number().min(0),
  end: z.number().gt(0),
}).refine((mark) => mark.end > mark.start, 'Word timing interval must be positive');

const visualTemplate = z.enum(['phone', 'products', 'receipts', 'conversation', 'calendar', 'ledger', 'reaction', 'payoff']);
const graphicSchema = z.object({
  kind: z.enum(['phone', 'receipts', 'calendar', 'ledger', 'stack', 'bricks']),
  x: unit, y: unit, width: size, height: size,
  count: z.number().int().min(1).max(3).default(1),
  labels: z.array(z.object({label: z.string().min(1).max(28), value: z.string().min(1).max(18), revealAtWord: z.number().int().min(1).optional()})).max(3).default([]),
  countRevealAtWord: z.number().int().min(1).optional(),
}).refine((g) => g.x + g.width <= 1 + 1e-9 && g.y + g.height <= 1 + 1e-9, 'Graphic must fit in frame');

export const sceneSchema = z.object({
  title: z.string().trim().min(1),
  body: z.string().trim().min(1),
  durationSeconds: z.number().min(0.5).max(180),
  accent: z.string().regex(/^#[0-9A-Fa-f]{6}$/).default('#B7FF3C'),
  image: z.string().optional(),
  caption: z.string().trim().min(1).optional(),
  layout: z.literal('story').optional(),
  layers: z.array(storyLayerSchema).max(32).optional(),
  captionWords: z.union([z.literal(1), z.literal(2)]).optional(),
  captionY: unit.optional(),
  wordTimings: z.array(wordTimingSchema).optional(),
  visualTemplate: visualTemplate.optional(),
  graphic: graphicSchema.optional(),
}).superRefine((scene, ctx) => {
  if ([scene.layers, scene.captionWords, scene.captionY, scene.wordTimings, scene.visualTemplate, scene.graphic].some((value) => value !== undefined) && scene.layout !== 'story') {
    ctx.addIssue({code: 'custom', message: 'Story layout is required for story layer and caption options'});
  }
  if (scene.wordTimings) {
    const words = scene.caption?.trim().split(/\s+/) ?? [];
    if (!scene.caption || words.length !== scene.wordTimings.length || scene.wordTimings.some((mark, i) => mark.word !== words[i])) {
      ctx.addIssue({code: 'custom', message: 'Word timings must match the scene caption in order'});
    }
    if (scene.wordTimings.some((mark, i) => mark.end > scene.durationSeconds + 1e-9 || (i > 0 && mark.start < scene.wordTimings![i - 1].end))) {
      ctx.addIssue({code: 'custom', message: 'Word timings must be ordered, non-overlapping and inside the scene'});
    }
  }
  const wordCount = scene.caption?.trim().split(/\s+/).length ?? 0;
  const cues = [...(scene.layers ?? []).map((layer) => layer.revealAtWord),
    ...(scene.graphic?.labels ?? []).map((row) => row.revealAtWord), scene.graphic?.countRevealAtWord];
  if (cues.some((cue) => cue !== undefined && cue > wordCount)) {
    ctx.addIssue({code: 'custom', message: 'Visual reveal cues must refer to an existing caption word'});
  }
});

const followCtaSchema = z.object({
  label: z.string().trim().min(1).default('Follow'),
  confirmedLabel: z.string().trim().min(1).default('Following'),
  durationSeconds: z.number().min(0.5).max(3).default(1.5),
  confirmAfterSeconds: z.number().gt(0).default(0.67),
  audio: localAsset.optional(),
  audioVolume: unit.default(0.2),
}).refine((cta) => cta.confirmAfterSeconds < cta.durationSeconds,
  'Follow confirmation must occur before the button ends');

export const videoSchema = z.object({
  headline: z.string().trim().min(1),
  narration: z.string().trim().min(1),
  scenes: z.array(sceneSchema).min(1).max(60),
  voiceover: z.string().optional(),
  voiceVolume: z.number().min(0).max(1).default(1),
  music: z.string().optional(),
  musicVolume: z.number().min(0).max(1).default(0.08),
  handle: z.string().default('@AInsider'),
  callToAction: z.string().default('Sígueme para más'),
  brandName: z.string().default('AINSIDER'),
  brandTagline: z.string().default('IA PRÁCTICA'),
  followCta: followCtaSchema.optional(),
}).refine((video) => !video.followCta || video.followCta.durationSeconds <= video.scenes[video.scenes.length - 1].durationSeconds,
  'Follow CTA must fit within the last scene');

export type VideoProps = z.infer<typeof videoSchema>;
export type Scene = z.infer<typeof sceneSchema>;

export const getDurationSeconds = (props: VideoProps) =>
  props.scenes.reduce((total, scene) => total + scene.durationSeconds, 0);

export const getDurationFrames = (props: VideoProps, fps: number) =>
  props.scenes.reduce((total, scene) => total + Math.round(scene.durationSeconds * fps), 0);
