import { act } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';

type Fetch = (url: string, init: RequestInit & { signal: AbortSignal }) => Promise<Response>;

/** Stands in for the server in every test of this file, and the clock moves only with pass(). */
export function fakeServer() {
  const fetchMock = vi.fn<Fetch>();
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal('fetch', fetchMock);
  });
  afterEach(() => {
    fetchMock.mockReset();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });
  return fetchMock;
}

export const answer = (status: number, body: string) => new Response(body, { status });
export const ok = () => answer(200, '{"status":"ok","version":"dev"}');

/** A server that takes the question and then says nothing, until the asker gives up */
export const hangs: Fetch = (_url, { signal }) =>
  new Promise((_, fail) => {
    signal.addEventListener('abort', () => {
      fail(signal.reason as Error);
    });
  });

export async function pass(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}
