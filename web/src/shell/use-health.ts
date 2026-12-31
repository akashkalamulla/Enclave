import { useEffect, useState } from 'react';

export type Health =
  | { state: 'checking' }
  | { state: 'up' | 'not-ready'; version: string }
  | { state: 'no-answer' };

/** Counted from the end of the last question, so two questions never run at the same time */
export const ASK_EVERY_MS = 10_000;
export const GIVE_UP_MS = 3_000;

const NO_ANSWER: Health = { state: 'no-answer' };

/** Asks the server again and again if it works, as long as the page is open. */
export function useHealth(): Health {
  const [health, setHealth] = useState<Health>({ state: 'checking' });

  useEffect(() => {
    const page = new AbortController();
    let next: number | undefined;

    async function ask(): Promise<void> {
      const answer = await askOnce(page.signal);
      if (page.signal.aborted) return;
      setHealth(answer);
      next = window.setTimeout(() => void ask(), ASK_EVERY_MS);
    }

    void ask();
    return () => {
      page.abort();
      window.clearTimeout(next);
    };
  }, []);

  return health;
}

/** One question. It never fails: everything that goes wrong is "no answer". */
async function askOnce(pageIsLeft: AbortSignal): Promise<Health> {
  // Not AbortSignal.timeout: the clock of the tests can't move that one
  const tooLate = new AbortController();
  const timer = window.setTimeout(() => {
    tooLate.abort();
  }, GIVE_UP_MS);
  try {
    // The only fetch that is written by hand. Feature 2 replaces it with the generated client
    const response = await fetch('/api/v1/healthz', {
      cache: 'no-store',
      signal: AbortSignal.any([pageIsLeft, tooLate.signal]),
    });
    return understand(response.status, await response.json());
  } catch {
    return NO_ANSWER;
  } finally {
    window.clearTimeout(timer);
  }
}

function understand(status: number, body: unknown): Health {
  if (typeof body !== 'object' || body === null) return NO_ANSWER;
  if (!('status' in body && 'version' in body && typeof body.version === 'string')) return NO_ANSWER;
  if (status === 200 && body.status === 'ok') return { state: 'up', version: body.version };
  if (status === 503 && body.status === 'not ok') return { state: 'not-ready', version: body.version };
  return NO_ANSWER;
}
