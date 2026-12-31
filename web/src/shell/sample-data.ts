import type { SideMenuProps } from './SideMenu';

/** The only place with invented values: the numbers of the approved picture.
    Each one becomes real with its own feature, and then it leaves this file. */
export const sample: Omit<SideMenuProps, 'active'> & { unreadAlerts: number } = {
  counts: { shared: 3, security: 1, activity: 7 },
  locksIn: '14:32',
  pool: {
    percent: '45%',
    used: '26.6 GB',
    total: '59 GB',
    accounts: '5 free accounts',
    poolShare: 39.7,
    primaryShare: 5.4,
  },
  unreadAlerts: 2,
};
