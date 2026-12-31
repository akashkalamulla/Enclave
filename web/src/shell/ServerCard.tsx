import { Server } from 'lucide-react';
import { StatusBadge } from '../ui/StatusBadge';
import { TONE_LOOKS } from '../ui/tones';
import { badgeFor } from './badge';
import { useHealth, type Health } from './use-health';

/** Shows if the server runs. It goes away when the real page "All files" is built (feature 10). */
export function ServerCard(): React.JSX.Element {
  const health = useHealth();
  const { text, tone } = badgeFor(health.state);
  return (
    <section className="glass flex items-center gap-3.5 rounded-bar p-4">
      <span className={`grid size-10 shrink-0 place-items-center rounded-control ${TONE_LOOKS[tone]}`}>
        <Server aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="font-display text-lg leading-[22px] font-semibold">Server</h2>
        <p className="text-[13px] leading-5 text-soft">{lineFor(health)}</p>
      </div>
      <StatusBadge tone={tone}>{text}</StatusBadge>
    </section>
  );
}

function lineFor(health: Health): string {
  switch (health.state) {
    case 'checking':
      return 'Asking the server';
    case 'up':
      return `Version ${health.version}`;
    case 'not-ready':
      return `Version ${health.version}. One of its parts has a problem.`;
    case 'no-answer':
      return 'This page works, but the server behind it does not answer.';
  }
}
