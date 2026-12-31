// @vitest-environment node
import { ESLint } from 'eslint';
import { expect, test } from 'vitest';

const eslint = new ESLint();

test.each([
  ["localStorage.setItem('a', 'b')", 'no-restricted-globals'],
  ["window.localStorage.setItem('a', 'b')", 'no-restricted-properties'],
  ['window.sessionStorage.clear()', 'no-restricted-properties'],
  ['globalThis.sessionStorage.clear()', 'no-restricted-properties'],
  ["indexedDB.open('a')", 'no-restricted-globals'],
  ["caches.open('a')", 'no-restricted-globals'],
  ["eval('1')", 'no-eval'],
  ["new Function('1')", 'no-new-func'],
  ["export const a = <p dangerouslySetInnerHTML={{ __html: 'x' }} />", 'no-restricted-syntax'],
  ["export const a = { dangerouslySetInnerHTML: { __html: 'x' } }", 'no-restricted-syntax'],
])(
  'the code checker refuses %s',
  async (code, rule) => {
    const [result] = await eslint.lintText(code, { filePath: 'src/main.tsx' });
    expect(result?.messages.map((message) => message.ruleId)).toContain(rule);
  },
  // The first one loads all types
  60_000,
);
