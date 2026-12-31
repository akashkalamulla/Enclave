import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { TopBar } from './TopBar';

test('the top bar has search, alerts and account', () => {
  render(<TopBar unreadAlerts={2} />);
  expect(screen.getByRole('searchbox', { name: 'Search your vault' })).toHaveAttribute(
    'placeholder',
    'Search your vault. It runs on this device, never on the server.',
  );
  expect(screen.getByRole('button', { name: 'Alerts, 2 unread' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Account menu' })).toBeInTheDocument();
});
