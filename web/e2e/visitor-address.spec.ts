import { type APIRequestContext, expect, test } from '@playwright/test';

/**
 * A device in Tailscale. The program in front of Caddy writes its address into this header.
 * The network is only for measuring, so nobody has these addresses. Each run takes other ones,
 * because the last one has locked an address for a while.
 */
function someDevice() {
  const number = () => String(Math.floor(Math.random() * 256));
  return { 'X-Forwarded-For': `198.18.${number()}.${number()}` };
}

type Device = ReturnType<typeof someDevice>;

const guess = (request: APIRequestContext, device: Device) =>
  request.post('/api/v1/auth/password', {
    headers: device,
    data: { email: 'nobody@example.com', password: 'not the right one', code: '123456' },
  });

test('each device has tries of its own, also behind the web server', async ({ request }) => {
  const [phone, tablet] = [someDevice(), someDevice()];
  for (const left of [4, 3, 2, 1]) {
    const answer = await guess(request, phone);
    expect(answer.status()).toBe(401);
    expect(await answer.json()).toEqual({ code: 'wrong_sign_in', tries_left: left, lock_seconds: 900 });
  }
  // The fifth one, and one more
  for (const answer of [await guess(request, phone), await guess(request, phone)]) {
    expect(answer.status()).toBe(423);
    expect(await answer.json()).toMatchObject({ code: 'locked', tries_left: 0 });
  }
  const other = await request.get('/api/v1/auth/tries', { headers: tablet });
  expect(await other.json()).toEqual({ tries_left: 5, lock_seconds: 900 });
});
