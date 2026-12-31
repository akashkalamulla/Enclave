import { expect, test } from 'vitest';
import { badgeFor } from './badge';

test.each([
  ['checking', { text: 'Checking', tone: 'idle' }],
  ['up', { text: 'Running', tone: 'ok' }],
  ['not-ready', { text: 'Not ready', tone: 'warn' }],
  ['no-answer', { text: 'No answer', tone: 'bad' }],
] as const)('the badge for "%s"', (state, badge) => {
  expect(badgeFor(state)).toEqual(badge);
});
