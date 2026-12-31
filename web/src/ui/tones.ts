/** How good or bad something is. The colour never stands alone: a word is always next to it. */
export type Tone = 'idle' | 'ok' | 'warn' | 'bad';

export const TONE_LOOKS: Record<Tone, string> = {
  idle: 'bg-active text-nav',
  ok: 'bg-teal-tint text-teal',
  warn: 'bg-orange-tint text-orange',
  bad: 'bg-rose-tint text-rose',
};
