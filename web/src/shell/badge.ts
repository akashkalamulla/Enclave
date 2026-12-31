import type { Tone } from '../ui/tones';
import type { Health } from './use-health';

/** The word and the colour of the badge on the card "Server". */
export function badgeFor(state: Health['state']): { text: string; tone: Tone } {
  switch (state) {
    case 'checking':
      return { text: 'Checking', tone: 'idle' };
    case 'up':
      return { text: 'Running', tone: 'ok' };
    case 'not-ready':
      return { text: 'Not ready', tone: 'warn' };
    case 'no-answer':
      return { text: 'No answer', tone: 'bad' };
  }
}
