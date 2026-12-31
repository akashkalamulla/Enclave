import { request as rawRequest } from 'node:http';
import { AxeBuilder } from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const CSP =
  "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self' blob:; " +
  "media-src 'self' blob:; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; " +
  "form-action 'self'; frame-ancestors 'none'; require-trusted-types-for 'script'";

/** On every answer, also on errors and on the answers of the server */
const STRICT = {
  'content-security-policy': CSP,
  'strict-transport-security': 'max-age=31536000',
  'cross-origin-opener-policy': 'same-origin',
  'cross-origin-resource-policy': 'same-origin',
  'referrer-policy': 'no-referrer',
  'x-content-type-options': 'nosniff',
  'permissions-policy':
    'camera=(), microphone=(), geolocation=(), payment=(), publickey-credentials-get=(self), publickey-credentials-create=(self)',
};

test('the page works under the strict rules', async ({ page, baseURL }) => {
  const problems: string[] = [];
  page.on('console', (message) => {
    if (message.type() === 'error') problems.push(message.text());
  });
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('request', (request) => {
    if (!request.url().startsWith(baseURL!)) problems.push(request.url());
  });
  await page.goto('/');
  await expect(page.getByRole('status')).toHaveText('Running');
  await expect(page.getByText('Version check')).toBeVisible();

  const fonts = await page.evaluate(() =>
    [...document.fonts].filter((font) => font.status === 'loaded').map((font) => font.family.replaceAll('"', '')),
  );
  expect(fonts).toEqual(expect.arrayContaining(['Inter Variable', 'Space Grotesk Variable']));

  const stored = await page.evaluate(async () => [
    localStorage.length,
    sessionStorage.length,
    (await indexedDB.databases()).length,
    (await caches.keys()).length,
  ]);
  expect(stored).toEqual([0, 0, 0, 0]);
  expect(problems).toEqual([]);
  await page.getByRole('navigation', { name: 'Main menu' }).screenshot({ path: 'e2e-results/SideMenu.png' });
  await page.getByRole('banner').screenshot({ path: 'e2e-results/TopBar.png' });
});

test('everybody can use it', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('status')).toHaveText('Running');
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test('the web server answers as decided', async ({ request }) => {
  const home = await request.get('/recent');
  expect(home.status()).toBe(200);
  expect(home.headers()).toMatchObject({ ...STRICT, 'cache-control': 'no-cache' });

  const script = /\/assets\/[^"]+\.js/.exec(await home.text())![0];
  const file = await request.get(script);
  expect(file.headers()).toMatchObject({ ...STRICT, 'cache-control': 'public, max-age=31536000, immutable' });
  expect((await request.get(`${script}.map`)).status()).toBe(404); // no public source maps

  const gone = await request.get('/assets/gone.js');
  expect(gone.status()).toBe(404);
  expect(gone.headers()).toMatchObject(STRICT);
  expect(gone.headers()['cache-control'] ?? '').not.toContain('immutable');

  const health = await request.get('/api/v1/healthz');
  expect(health.headers()).toMatchObject({ ...STRICT, 'x-enclave-version': 'check', 'cache-control': 'no-store' });

  for (const answer of [home, file, gone, health]) expect(answer.headers()['server']).toBeUndefined();

  expect(await statusFor('localhost')).toBe(200);
  expect(await statusFor('evil.example')).toBe(421);
});

/** A web page that you visit could point its own name at your PC. Then the browser sends that name. */
function statusFor(host: string): Promise<number | undefined> {
  return new Promise((resolve, reject) => {
    rawRequest({ host: 'localhost', port: 8080, path: '/api/v1/healthz', headers: { Host: host } }, (answer) => {
      answer.resume();
      resolve(answer.statusCode);
    })
      .on('error', reject)
      .end();
  });
}
