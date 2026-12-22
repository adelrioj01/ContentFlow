import {z} from 'zod';

export const sceneSchema = z.object({
  title: z.string().trim().min(1),
  body: z.string().trim().min(1),
  durationSeconds: z.number().min(0.5).max(180),
  accent: z.string().regex(/^#[0-9A-Fa-f]{6}$/).default('#B7FF3C'),
  image: z.string().optional(),
  caption: z.string().trim().min(1).optional(),
});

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
});

export type VideoProps = z.infer<typeof videoSchema>;
export type Scene = z.infer<typeof sceneSchema>;

export const getDurationSeconds = (props: VideoProps) =>
  props.scenes.reduce((total, scene) => total + scene.durationSeconds, 0);

export const getDurationFrames = (props: VideoProps, fps: number) =>
  props.scenes.reduce((total, scene) => total + Math.round(scene.durationSeconds * fps), 0);
