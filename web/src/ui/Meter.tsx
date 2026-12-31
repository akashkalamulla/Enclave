type MeterProps = {
  label: string;
  /** The number in words, like "45%" */
  text: string;
  /** Each part of the bar, in percent of the whole width */
  parts: readonly { share: number; colour: 'pool' | 'primary' }[];
};

const COLOURS = { pool: 'bg-bar-pool', primary: 'bg-bar-primary' };

export function Meter({ label, text, parts }: MeterProps): React.JSX.Element {
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(parts.reduce((sum, part) => sum + part.share, 0))}
      aria-valuetext={text}
      className="flex h-[7px] gap-0.5 overflow-hidden rounded-full bg-track"
    >
      {parts.map((part) => (
        <div key={part.colour} className={COLOURS[part.colour]} style={{ width: `${String(part.share)}%` }} />
      ))}
    </div>
  );
}
