import js from '@eslint/js';
import { defineConfig, globalIgnores } from 'eslint/config';
import reactHooks from 'eslint-plugin-react-hooks';
import globals from 'globals';
import tseslint from 'typescript-eslint';

// Nothing of the vault may stay in the browser
const STORAGE = ['localStorage', 'sessionStorage', 'indexedDB', 'caches'];
const message = 'Nothing is saved in the browser. See web/CLAUDE.md.';

export default defineConfig(
  globalIgnores(['dist', 'e2e-results']),
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  reactHooks.configs.flat.recommended,
  {
    languageOptions: { parserOptions: { projectService: true }, globals: globals.browser },
    linterOptions: { reportUnusedDisableDirectives: 'error' },
    rules: {
      'no-eval': 'error',
      'no-new-func': 'error',
      'no-restricted-globals': ['error', ...STORAGE.map((name) => ({ name, message }))],
      'no-restricted-properties': [
        'error',
        ...['window', 'globalThis', 'self'].flatMap((object) =>
          STORAGE.map((property) => ({ object, property, message })),
        ),
      ],
      'no-restricted-syntax': [
        'error',
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML'], Property[key.name='dangerouslySetInnerHTML'], Property[key.value='dangerouslySetInnerHTML']",
          message: 'Names are always shown as text, never as markup.',
        },
      ],
    },
  },
  {
    files: ['src/**/*.test.{ts,tsx}', 'e2e/**'],
    rules: { '@typescript-eslint/no-non-null-assertion': 'off' },
  },
  // The robot looks into these places to prove that they are empty
  { files: ['e2e/**'], rules: { 'no-restricted-globals': 'off' } },
  // This file itself: plain JavaScript without types
  { files: ['**/*.js'], extends: [tseslint.configs.disableTypeChecked] },
);
