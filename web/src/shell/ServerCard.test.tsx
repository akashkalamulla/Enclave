import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { answer, ok, pass, fakeServer } from '../test/fake-server';
import { ServerCard } from './ServerCard';

const fetchMock = fakeServer();

test.each([
  ['Running', 'Version dev', () => Promise.resolve(ok())],
  [
    'Not ready',
    'Version dev. One of its parts has a problem.',
    () => Promise.resolve(answer(503, '{"status":"not ok","version":"dev"}')),
  ],
  [
    'No answer',
    'This page works, but the server behind it does not answer.',
    () => Promise.reject(new TypeError('down')),
  ],
])('the card says "%s"', async (badge, line, server) => {
  fetchMock.mockImplementation(server);
  render(<ServerCard />);
  expect(screen.getByRole('status')).toHaveTextContent('Checking');
  expect(screen.getByText('Asking the server')).toBeInTheDocument();
  await pass(0);
  expect(screen.getByRole('heading', { name: 'Server' })).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent(badge);
  expect(screen.getByText(line)).toBeInTheDocument();
});
