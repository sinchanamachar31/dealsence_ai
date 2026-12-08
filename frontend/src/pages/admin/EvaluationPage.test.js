import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import App from '../../App';

const enterprise = {
  id: 1,
  company_name: 'Evaluation Enterprise',
  industry: 'Food',
  monthly_budget: 10000,
};
const promotion = {
  id: 3,
  enterprise_id: 1,
  title: 'Food Launch',
  product_name: 'Millet Bowl',
  category: 'Healthy Food & Nutrition',
  flat_fee: 1000,
};
const creators = [
  { sim_creator_id: 1, niche: 'Healthy Food & Nutrition', available_for_promo: true },
  { sim_creator_id: 2, niche: 'Healthy Food & Nutrition', available_for_promo: true },
  { sim_creator_id: 3, niche: 'Tech & Student Productivity', available_for_promo: true },
];

const response = (payload) => Promise.resolve({
  ok: true,
  status: 200,
  json: async () => payload,
});

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch (error) {
    // The test can still use the in-memory session if browser storage is unavailable.
  }
  window.history.replaceState({}, '', '/login');
  global.fetch = jest.fn((url) => {
    const path = new URL(String(url)).pathname;
    if (path === '/api/enterprise/enterprises') return response([enterprise]);
    if (path === '/api/enterprise/promotions') return response([promotion]);
    if (path === '/api/enterprise/creators') return response(creators);
    if (path === '/api/sim/creators') return response([]);
    if (path === '/api/match') {
      return response({
        embedding_engine: 'tfidf_cosine',
        results: [
          { sim_creator_id: 1, niche: creators[0].niche },
          { sim_creator_id: 2, niche: creators[1].niche },
          { sim_creator_id: 3, niche: creators[2].niche },
        ],
      });
    }
    if (path === '/api/match/baseline') {
      return response({
        results: [
          { sim_creator_id: 1, niche: creators[0].niche },
          { sim_creator_id: 3, niche: creators[2].niche },
        ],
      });
    }
    if (path === '/api/match/feedback/summary') {
      return response({ accepted: 0, rejected: 0, total: 0 });
    }
    return response([]);
  });
});

afterEach(() => {
  jest.restoreAllMocks();
});

test('evaluation compares both rankings using seeded niche relevance', async () => {
  render(<App />);
  fireEvent.click(await screen.findByRole('button', { name: /^Admin/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Continue to Admin' }));
  fireEvent.click(await screen.findByRole('link', { name: 'Evaluation' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Run evaluation' }));

  expect(await screen.findByText(/Ground truth is the seeded creator niche matching the promotion category exactly/)).toBeInTheDocument();
  expect(screen.getByText('0.667')).toBeInTheDocument();
  expect(screen.getByText('0.333')).toBeInTheDocument();
  expect(screen.getByText('0.613')).toBeInTheDocument();
});
