import { renderHook } from '@testing-library/react';
import { StrictMode } from 'react';
import { expect, test } from 'vitest';
import { answer, hangs, ok, pass, fakeServer } from '../test/fake-server';
import { ASK_EVERY_MS, GIVE_UP_MS, useHealth } from './use-health';

const fetchMock = fakeServer();

test.each([
  [answer(200, '{"status":"ok","version":"dev"}'), { state: 'up', version: 'dev' }],
  [answer(503, '{"status":"not ok","version":"dev"}'), { state: 'not-ready', version: 'dev' }],
  [answer(500, 'Internal Server Error'), { state: 'no-answer' }],
  [answer(200, '<!doctype html>'), { state: 'no-answer' }],
  [answer(200, '{}'), { state: 'no-answer' }],
  [answer(200, 'null'), { state: 'no-answer' }],
  [answer(200, '{"status":"not ok","version":"dev"}'), { state: 'no-answer' }],
  [answer(503, '{"status":"ok","version":"dev"}'), { state: 'no-answer' }],
])('it understands the answer', async (response, health) => {
  fetchMock.mockResolvedValue(response);
  const { result } = renderHook(() => useHealth());
  expect(result.current).toEqual({ state: 'checking' });
  await pass(0);
  expect(result.current).toEqual(health);
});

test('it asks the server and takes nothing from the cache', async () => {
  fetchMock.mockResolvedValue(ok());
  renderHook(() => useHealth());
  await pass(0);
  expect(fetchMock).toHaveBeenCalledWith('/api/v1/healthz', expect.objectContaining({ cache: 'no-store' }));
});

test('it recovers without a reload', async () => {
  fetchMock.mockRejectedValueOnce(new TypeError('down')).mockResolvedValue(ok());
  const { result } = renderHook(() => useHealth());
  await pass(0);
  expect(result.current).toEqual({ state: 'no-answer' });
  await pass(ASK_EVERY_MS);
  expect(result.current).toEqual({ state: 'up', version: 'dev' });
});

test('a server that hangs counts as no answer', async () => {
  fetchMock.mockImplementation(hangs);
  const { result } = renderHook(() => useHealth());
  await pass(GIVE_UP_MS);
  expect(result.current).toEqual({ state: 'no-answer' });
});

test('a server that stops in the middle of its answer counts as no answer', async () => {
  fetchMock.mockImplementation((_url, { signal }) => {
    const half = new ReadableStream({
      start(stream) {
        stream.enqueue(new TextEncoder().encode('{"status":'));
        signal.addEventListener('abort', () => {
          stream.error(signal.reason);
        });
      },
    });
    return Promise.resolve(new Response(half));
  });
  const { result } = renderHook(() => useHealth());
  await pass(GIVE_UP_MS);
  expect(result.current).toEqual({ state: 'no-answer' });
});

test('it notices after 13 seconds at most that the server is gone', async () => {
  fetchMock.mockResolvedValueOnce(ok()).mockImplementation(hangs);
  const { result } = renderHook(() => useHealth());
  await pass(0);
  expect(result.current).toEqual({ state: 'up', version: 'dev' });
  await pass(13_000);
  expect(result.current).toEqual({ state: 'no-answer' });
});

test('it stops asking when the page is left', async () => {
  fetchMock.mockResolvedValue(ok());
  const { unmount } = renderHook(() => useHealth());
  await pass(0);
  unmount();
  await pass(60_000);
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

test('React starts it twice while building, and only one of them goes on', async () => {
  fetchMock.mockImplementationOnce(hangs).mockImplementation(() => Promise.resolve(ok()));
  const { result } = renderHook(() => useHealth(), { wrapper: StrictMode });
  await pass(0);
  expect(result.current).toEqual({ state: 'up', version: 'dev' });
  expect(fetchMock).toHaveBeenCalledTimes(2);
  await pass(ASK_EVERY_MS);
  expect(result.current).toEqual({ state: 'up', version: 'dev' });
  expect(fetchMock).toHaveBeenCalledTimes(3);
});
