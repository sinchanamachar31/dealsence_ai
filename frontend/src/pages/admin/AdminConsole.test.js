import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from '../../App';

const enterprise = {
  id: 1,
  company_name: 'Demo Enterprise',
  industry: 'Food',
  monthly_budget: 50000,
};
const promotion = {
  id: 4,
  enterprise_id: 1,
  title: 'Millet Bowl Launch',
  product_name: 'Millet Bowl',
  category: 'Healthy Food & Nutrition',
  flat_fee: 2500,
  status: 'active',
};
const factors = [
  { factor: 'audience_relevance', score: 90, weight: 0.78, contribution: 70.2 },
  { factor: 'creator_product_compatibility', score: 80, weight: 0.07, contribution: 5.6 },
  { factor: 'deal_quality', score: 70, weight: 0.03, contribution: 2.1 },
  { factor: 'historical_performance', score: 50, weight: 0.1, contribution: 5 },
  { factor: 'budget_compatibility', score: 80, weight: 0.02, contribution: 1.6 },
];
const reachCreator = {
  sim_creator_id: 8,
  creator_name: 'Reach Candidate',
  creator_handle: '@reach.candidate',
  niche: 'Healthy Food & Nutrition',
  followers: 1000000,
  recommended_fee: 2000,
  match_score: 84.5,
  rank: 1,
  breakdown: factors,
  explanation: 'Strong reach and category fit.',
  missing_evidence: [],
  evidence: {
    data_source: 'Creator profile and audience comments',
    last_updated: '2026-01-01T00:00:00',
    missing_fields: [],
    anomaly_flags: [],
    evidence_confidence: 'high',
  },
};
const budgetCreator = {
  ...reachCreator,
  sim_creator_id: 9,
  creator_name: 'Budget Candidate',
  creator_handle: '@budget.candidate',
  followers: 2500,
  recommended_fee: 50,
  match_score: 82,
  evidence: {
    ...reachCreator.evidence,
    missing_fields: ['creator_bio'],
    evidence_confidence: 'low',
  },
};

function response(payload) {
  return Promise.resolve({
    ok: true,
    status: 200,
    json: async () => payload,
  });
}

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch (error) {
    // The test can still use the in-memory session if browser storage is unavailable.
  }
  window.history.replaceState({}, '', '/login');
  global.fetch = jest.fn((url, options = {}) => {
    const path = new URL(String(url)).pathname;
    if (path === '/api/enterprise/enterprises') return response([enterprise]);
    if (path === '/api/enterprise/promotions') return response([promotion]);
    if (path === '/api/enterprise/creators') {
      return response([{
        sim_creator_id: 8,
        creator_name: reachCreator.creator_name,
        creator_handle: reachCreator.creator_handle,
        niche: reachCreator.niche,
        followers: reachCreator.followers,
        engagement_rate: 0.05,
        promotion_id: null,
        available_for_promo: true,
      }]);
    }
    if (path === '/api/match/feedback/summary') {
      return response({ accepted: 0, rejected: 0, total: 0 });
    }
    if (path === '/api/internal/comments/sync') {
      return response({
        synced_comments: 120,
        creator_snapshots_updated: 40,
        category_snapshots_updated: 5,
      });
    }
    if (path === '/api/internal/creators/recompute-scores') {
      return response({ creators_updated: 40 });
    }
    if (path === '/api/match/whatif') {
      return response({
        results: [{ ...budgetCreator, rank: 1 }, { ...reachCreator, rank: 2 }],
        changes: [
          { sim_creator_id: 9, old_rank: 2, new_rank: 1, rank_delta: 1 },
          { sim_creator_id: 8, old_rank: 1, new_rank: 2, rank_delta: -1 },
        ],
      });
    }
    if (path === '/api/match') {
      return response({ results: [reachCreator, { ...budgetCreator, rank: 2 }] });
    }
    if (path === '/api/enterprise/creators/9/assign-promotion') {
      return response({ message: 'Creator promotion updated' });
    }
    if (path === '/api/match/feedback') {
      return response({ id: 1, decision: JSON.parse(options.body).decision });
    }
    return response([]);
  });
});

afterEach(() => {
  jest.restoreAllMocks();
});

test('admin can switch objectives, inspect evidence, and assign a ranked creator', async () => {
  render(<App />);
  fireEvent.click(await screen.findByRole('button', { name: /^Admin/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Continue to Admin' }));
  fireEvent.click(await screen.findByRole('link', { name: 'Match workbench' }));

  fireEvent.change(await screen.findByRole('textbox', { name: /Product name/ }), {
    target: { value: 'Millet Bowl' },
  });
  fireEvent.change(screen.getByRole('textbox', { name: /Category/ }), {
    target: { value: 'Healthy Food & Nutrition' },
  });
  fireEvent.change(screen.getByRole('textbox', { name: /Product description/ }), {
    target: { value: 'A practical meal for busy students.' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Run match' }));
  expect(await screen.findByText('Reach Candidate')).toBeInTheDocument();

  const objectivePicker = screen.getAllByRole('combobox', { name: 'What-if objective' })[0];
  fireEvent.mouseDown(objectivePicker);
  fireEvent.click(await screen.findByRole('option', { name: 'Minimize cost per click' }));
  expect(await screen.findByText('Budget Candidate')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/match/whatif'),
    expect.objectContaining({ method: 'POST' }),
  );

  fireEvent.click(screen.getAllByRole('button', { name: 'Autopsy' })[0]);
  expect(await screen.findByRole('heading', { name: 'Trust Radar' })).toBeInTheDocument();
  expect(screen.getAllByLabelText('Evidence confidence: low')).toHaveLength(2);
  expect(screen.getByText('Match Autopsy')).toBeInTheDocument();
  expect(screen.queryByText('No score breakdown')).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Feedback reason'), {
    target: { value: 'Audience comments show interest.' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Accept match' }));
  expect(await screen.findByText('Feedback recorded: accept.')).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/match/feedback'),
    expect.objectContaining({
      method: 'POST',
      body: expect.stringContaining('"decision":"accept"'),
    }),
  );
  fireEvent.click(screen.getByRole('button', { name: 'Close' }));

  fireEvent.click(screen.getAllByRole('button', { name: 'Assign' })[0]);
  const dialog = await screen.findByRole('dialog');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Assign promotion' }));
  await waitFor(() => {
    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/enterprise/creators/9/assign-promotion'),
      expect.objectContaining({ method: 'POST' }),
    );
  });
});

test('admin overview displays counts and system tool results', async () => {
  render(<App />);
  fireEvent.click(await screen.findByRole('button', { name: /^Admin/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Continue to Admin' }));

  expect(await screen.findByText('Feedback accepted')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Sync audience comments' }));
  expect(await screen.findByText(/synced comments: 120/)).toBeInTheDocument();
  expect(global.fetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/internal/comments/sync'),
    expect.objectContaining({ method: 'POST' }),
  );
});
