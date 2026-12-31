type IconButtonProps = {
  /** What the button does, for people who can't see the icon */
  label: string;
  look?: 'square' | 'account';
  children: React.ReactNode;
};

const LOOKS = {
  square: 'rounded-control border-control-line bg-control',
  account: 'rounded-full border-account-line bg-account',
};

export function IconButton({ label, look = 'square', children }: IconButtonProps): React.JSX.Element {
  return (
    <button
      type="button"
      aria-label={label}
      className={`relative grid size-11 shrink-0 cursor-pointer place-items-center border text-main ${LOOKS[look]}`}
    >
      {children}
    </button>
  );
}
