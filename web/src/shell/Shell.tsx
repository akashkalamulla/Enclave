import { sample } from './sample-data';
import { SideMenu } from './SideMenu';
import { TopBar } from './TopBar';

type ShellProps = {
  /** Where you are, like "Vault › All files" */
  trail: string;
  title: string;
  children: React.ReactNode;
};

/** The frame around every page of the unlocked vault. */
export function Shell({ trail, title, children }: ShellProps): React.JSX.Element {
  const { unreadAlerts, ...menu } = sample;
  return (
    <div className="grid grid-cols-1 items-start gap-5 p-5 wide:grid-cols-[230px_minmax(0,1fr)]">
      <SideMenu active="files" {...menu} />
      <div className="grid grid-cols-1 gap-5">
        <TopBar unreadAlerts={unreadAlerts} />
        <main className="grid grid-cols-1 gap-5">
          <div>
            <p className="text-[13px] leading-4 text-soft">{trail}</p>
            <h1 className="font-display mt-1.5 text-[30px] leading-8 font-semibold">{title}</h1>
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}
