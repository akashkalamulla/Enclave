import { Bell, Search, User } from 'lucide-react';
import { IconButton } from '../ui/IconButton';

export function TopBar({ unreadAlerts }: { unreadAlerts: number }): React.JSX.Element {
  return (
    <header className="glass flex items-center gap-2.5 rounded-bar p-2.5">
      <label className="flex h-11 min-w-0 flex-1 items-center gap-3 rounded-control border border-line bg-field pr-3 pl-4 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-teal">
        <Search aria-hidden="true" className="text-soft" />
        <input
          type="search"
          aria-label="Search your vault"
          placeholder="Search your vault. It runs on this device, never on the server."
          className="min-w-0 flex-1 text-main outline-none placeholder:text-soft"
        />
        <kbd className="hidden rounded-chip border border-active-line px-[7px] font-mono text-xs leading-[22px] font-semibold text-nav wide:block">
          Ctrl K
        </kbd>
      </label>
      <IconButton label={`Alerts, ${String(unreadAlerts)} unread`}>
        <Bell />
        {unreadAlerts > 0 && <span className="absolute top-[11px] right-[11px] size-2 rounded-full bg-rose-strong" />}
      </IconButton>
      <IconButton label="Account menu" look="account">
        <User />
      </IconButton>
    </header>
  );
}
