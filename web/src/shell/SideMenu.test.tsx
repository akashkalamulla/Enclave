import { render, screen, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { sample } from './sample-data';
import { SideMenu } from './SideMenu';

test('the menu has the entries of the picture, in this order', () => {
  render(<SideMenu active="files" {...sample} />);
  const menu = within(screen.getByRole('navigation', { name: 'Main menu' }));
  expect(menu.getAllByRole('link').map((link) => link.textContent)).toEqual([
    'All files',
    'Recent',
    'Starred',
    'Shared links3',
    'Recycle bin',
    'Main pool',
    'Security center1',
    'Activity & alerts7',
  ]);
  expect(menu.getByRole('link', { name: 'All files' })).toHaveAttribute('aria-current', 'page');
  expect(menu.getByRole('link', { name: 'Recent' })).toHaveAttribute('aria-disabled', 'true');
  expect(menu.getByRole('button', { name: 'Lock vault now' })).toBeInTheDocument();
  for (const text of ['Vault unlocked', 'Auto-locks in 14:32', '45%', '26.6 GB', '5 free accounts']) {
    expect(menu.getByText(text)).toBeInTheDocument();
  }
});

test('the bar of the main pool says its number in words', () => {
  render(<SideMenu active="files" {...sample} />);
  expect(screen.getByRole('meter', { name: 'Main pool' })).toHaveAttribute('aria-valuetext', '45%');
});
