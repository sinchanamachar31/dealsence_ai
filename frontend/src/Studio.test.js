import { fireEvent, render, screen } from '@testing-library/react';
import App from './App';

const ok = data => Promise.resolve({ ok: true, json: async () => data });
const original = global.fetch;
beforeEach(() => {
  window.history.replaceState(null, '', '/studio');
  global.fetch = jest.fn().mockImplementationOnce(() => ok({
    active_creators: 1, token_required: true, database: 'postgresql', local_model: true,
  }));
});
afterEach(() => { global.fetch = original; });

async function submit() {
  render(<App />);
  const token = await screen.findByLabelText('Studio read token');
  for (const [label, value] of Object.entries({
    Product: 'Watch', Category: 'Technology', Brief: 'Outdoor GPS', 'Budget (₹)': '5000',
    Interests: 'fitness, hiking',
  })) fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.change(token, { target: { value: 'sample-token' } });
  fireEvent.click(screen.getByLabelText('Exclude over-budget creators'));
  fireEvent.click(screen.getByRole('button', { name: /Find creators/ }));
}

test('Studio sends the read token only as a header and explains fallback', async () => {
  global.fetch.mockImplementationOnce(() => ok({ results: [{
    external_creator_id: '421', rank: 1, name: 'Trail reviews', instagram_handle: '@trail',
    matching_mode: 'tfidf_fallback', match_score: 70, tfidf_similarity: 0.8,
    audience_evidence: { age: false }, possible_limitations: [],
    match_autopsy: { weighted_contributions: { niche_contribution: 21 } },
    trust_radar: { risk_level: 'Review' },
  }] }));
  await submit();
  expect(await screen.findByText('TF-IDF fallback')).toBeInTheDocument();
  expect(screen.getByText('Trail reviews')).toHaveAttribute('href', '/creator/trail');
  const [url, options] = global.fetch.mock.calls[1];
  expect(url).toMatch(/\/api\/instagram\/studio\/recommend$/);
  expect(options.headers.Authorization).toBe('Bearer sample-token');
  expect(options.body).not.toContain('sample-token');
  expect(JSON.parse(options.body)).toMatchObject({ budget: 5000, strict_budget: true, target_interests: ['fitness', 'hiking'] });
  fireEvent.click(screen.getByText('Match Autopsy'));
  expect(screen.getByText('niche contribution')).toBeInTheDocument();
  expect(screen.getByText(/MiniLM similarity Unavailable/)).toBeInTheDocument();
});

test('empty pool is distinct from failure', async () => {
  global.fetch.mockImplementationOnce(() => ok({ results: [] }));
  await submit();
  expect(await screen.findByText(/No eligible creators/)).toBeInTheDocument();
});

test('shows authorization failures without substituting a synthetic pool', async () => {
  global.fetch.mockResolvedValueOnce({ ok: false, json: async () => ({ detail: 'Token required' }) });
  await submit();
  expect(await screen.findByRole('alert')).toHaveTextContent('Token required');
  expect(global.fetch).toHaveBeenCalledTimes(2);
});
