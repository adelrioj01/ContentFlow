import {describe, expect, test} from 'bun:test';
import {videoSchema} from '../src/types';

const fixture = () => ({
  headline: 'Synthetic fixture',
  narration: 'One Two',
  scenes: [
    {title: 'One', body: 'One', caption: 'One', durationSeconds: 2.5},
    {title: 'Two', body: 'Two', caption: 'Two', durationSeconds: 2.5},
  ],
});

// Test the data contract only: no Remotion, browser, media or provider module
// is imported, and invented asset names are never resolved or opened.
describe('renderer-side asset references must be local', () => {
  const invalid = [
    'https://example.invalid/fixture.png',
    'http://example.invalid/fixture.mp3',
    '//example.invalid/fixture.png',
    'file:///fixture.png',
    'C:/fixture.png',
    '\\fixture.png',
    '/fixture.png',
    '../fixture.png',
    'images/../fixture.png',
    'data:image/png;base64,fixture',
    ' ',
  ];

  for (const reference of invalid) {
    test(`rejects nonlocal or invalid reference ${JSON.stringify(reference)}`, () => {
      const base = fixture();
      expect(videoSchema.safeParse({...base, voiceover: reference}).success).toBe(false);
      expect(videoSchema.safeParse({...base, music: reference}).success).toBe(false);
      expect(videoSchema.safeParse({
        ...base, scenes: [{...base.scenes[0], image: reference}, base.scenes[1]],
      }).success).toBe(false);
    });
  }

  test('accepts local assets with ordinary relative paths', () => {
    const base = fixture();
    const result = videoSchema.safeParse({
      ...base,
      voiceover: 'audio/narration.mp3',
      music: 'audio/background.mp3',
      scenes: [{...base.scenes[0], image: 'images/scene 01.png'}, base.scenes[1]],
    });
    expect(result.success).toBe(true);
  });

  test('accepts a silent fixture with no images or audio', () => {
    expect(videoSchema.safeParse(fixture()).success).toBe(true);
  });

  test('retains existing checks for layer and CTA audio references', () => {
    const base = fixture();
    expect(videoSchema.safeParse({
      ...base,
      scenes: [{...base.scenes[0], layout: 'story', layers: [
        {image: 'https://example.invalid/layer.png', x: 0, y: 0, width: 1, height: 1},
      ]}, base.scenes[1]],
    }).success).toBe(false);
    expect(videoSchema.safeParse({
      ...base, followCta: {audio: 'https://example.invalid/cta.mp3'},
    }).success).toBe(false);
  });
});
