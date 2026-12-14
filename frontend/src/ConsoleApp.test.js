import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import App from './App';

const demoEnterprise = {
  id: 1,
  company_name: 'Demo Foods Co.',
  industry: 'Food & Beverage',
};

const demoCreator = {
  id: 1,
  handle: '@seed.food01',
  display_name: 'Food Creator 01',
  niche: 'Healthy Food & Nutrition',
};

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch (error) {
    // The test can still render the in-memory demo session if storage is unavailable.
  }
  window.history.replaceState({}, '', '/login');
  global.fetch = jest.fn((url) => Promise.resolve({
    ok: true,
    json: async () => (
      String(url).includes('/api/enterprise/enterprises')
        ? [demoEnterprise]
        : [demoCreator]
    ),
  }));
});

afterEach(() => {
  jest.restoreAllMocks();
});

test.each([
  ['enterprise', 'Enterprise', 'Enterprise Console'],
  ['creator', 'Creator', 'DealSense Creator Hub'],
  ['admin', 'Admin', 'Admin Matchmaker'],
])('demo role picker opens the %s layout', async (role, buttonLabel, layoutTitle) => {
  render(<App />);

  expect(await screen.findByRole('heading', { name: 'Choose your workspace' })).toBeInTheDocument();
  if (role !== 'enterprise') {
    fireEvent.click(await screen.findByRole('button', { name: new RegExp(`^${buttonLabel}`) }));
  }
  fireEvent.click(await screen.findByRole('button', { name: `Continue to ${buttonLabel}` }));

  expect(await screen.findByText(`Signed in as ${buttonLabel}`)).toBeInTheDocument();
  expect(screen.getByText(layoutTitle)).toBeInTheDocument();
  expect(window.location.pathname).toBe(`/${role}`);
});
