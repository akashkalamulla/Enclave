import { TONE_LOOKS, type Tone } from './tones';

/** A short word with a dot. A screen reader says it again when it changes. */
export function StatusBadge({ tone, children }: { tone: Tone; children: string }): React.JSX.Element {
  return (
    <span
      role="status"
      className={`flex shrink-0 items-center gap-[7px] rounded-chip px-2.5 text-xs leading-[26px] font-semibold ${TONE_LOOKS[tone]}`}
    >
      <span className="size-[7px] rounded-full bg-current" />
      {children}
    </span>
  );
}
