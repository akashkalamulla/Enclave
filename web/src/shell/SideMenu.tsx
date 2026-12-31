import { Activity, Clock, Database, Folder, Link, Lock, ShieldCheck, Star, Trash2, type LucideIcon } from 'lucide-react';
import { IconButton } from '../ui/IconButton';
import { Logo } from '../ui/Logo';
import { Meter } from '../ui/Meter';

export type PageId = 'files' | 'recent' | 'starred' | 'shared' | 'bin' | 'pool' | 'security' | 'activity';

export type SideMenuProps = {
  active: PageId;
  counts: Partial<Record<PageId, number>>;
  locksIn: string;
  pool: {
    percent: string;
    used: string;
    total: string;
    accounts: string;
    poolShare: number;
    primaryShare: number;
  };
};

type Entry = {
  id: PageId;
  text: string;
  icon: LucideIcon;
  /** The address of the page. Without one, the page is not built yet */
  href?: string;
  /** The colours of the number behind the entry */
  countLook?: string;
};

const VAULT: Entry[] = [
  { id: 'files', text: 'All files', icon: Folder, href: '/' },
  { id: 'recent', text: 'Recent', icon: Clock },
  { id: 'starred', text: 'Starred', icon: Star },
  { id: 'shared', text: 'Shared links', icon: Link, countLook: 'bg-count-links-tint text-count-links' },
  { id: 'bin', text: 'Recycle bin', icon: Trash2 },
];

const PROTECTION: Entry[] = [
  { id: 'pool', text: 'Main pool', icon: Database },
  { id: 'security', text: 'Security center', icon: ShieldCheck, countLook: 'bg-count-security-tint text-orange' },
  { id: 'activity', text: 'Activity & alerts', icon: Activity, countLook: 'bg-count-activity-tint text-rose' },
];

export function SideMenu({ active, counts, locksIn, pool }: SideMenuProps): React.JSX.Element {
  const list = (entries: Entry[]) =>
    entries.map((entry) => (
      <MenuEntry key={entry.id} entry={entry} active={entry.id === active} count={counts[entry.id]} />
    ));

  return (
    <nav aria-label="Main menu" className="glass menu-glow flex flex-col gap-4 rounded-panel px-3.5 py-5">
      <div className="flex items-center gap-3 px-2">
        <Logo />
        <div>
          <p className="font-display text-[19px] leading-[22px] font-semibold">Enclave</p>
          <p className="text-xs leading-[19px] text-soft">Private cloud vault</p>
        </div>
      </div>

      <div className="flex items-center justify-between rounded-box border border-vault-line bg-vault py-2.5 pr-2.5 pl-3.5">
        <div>
          <p className="text-[13px] leading-5 font-semibold text-vault-title">Vault unlocked</p>
          <p className="text-xs leading-[19px] text-nav">Auto-locks in {locksIn}</p>
        </div>
        <IconButton label="Lock vault now">
          <Lock />
        </IconButton>
      </div>

      <div>
        <ul aria-label="Vault" className="grid gap-0.5">
          {list(VAULT)}
        </ul>
        <p id="menu-protection" className="px-3 pt-3.5 pb-2 text-xs leading-[18px] font-semibold text-soft">
          Protection
        </p>
        <ul aria-labelledby="menu-protection" className="grid gap-0.5">
          {list(PROTECTION)}
        </ul>
      </div>

      <div className="rounded-card border border-box-line bg-box p-3.5 text-xs leading-[19px] text-soft">
        <div className="flex justify-between">
          <span>Main pool</span>
          <span>{pool.percent}</span>
        </div>
        <p className="my-1.5 leading-6">
          <span className="font-display text-lg leading-6 font-semibold text-main">{pool.used}</span> of {pool.total}
        </p>
        <Meter
          label="Main pool"
          text={pool.percent}
          parts={[
            { share: pool.poolShare, colour: 'pool' },
            { share: pool.primaryShare, colour: 'primary' },
          ]}
        />
        <p className="mt-1.5">{pool.accounts}</p>
      </div>
    </nav>
  );
}

type MenuEntryProps = { entry: Entry; active: boolean; count: number | undefined };

function MenuEntry({ entry, active, count }: MenuEntryProps): React.JSX.Element {
  const Icon = entry.icon;
  const place = entry.href === undefined ? { 'aria-disabled': true, role: 'link' } : { href: entry.href };
  return (
    <li>
      <a
        {...place}
        aria-current={active ? 'page' : undefined}
        className={`flex h-11 items-center gap-3 rounded-control border px-3 font-medium ${
          active ? 'border-active-line bg-active text-white' : 'border-transparent text-nav'
        }`}
      >
        <Icon aria-hidden="true" className={active ? 'text-teal' : 'text-soft'} />
        <span>{entry.text}</span>
        {count !== undefined && (
          <span
            className={`ml-auto min-w-6 rounded-chip px-1.5 text-center text-xs leading-[22px] font-bold ${entry.countLook ?? ''}`}
          >
            {count}
          </span>
        )}
      </a>
    </li>
  );
}
