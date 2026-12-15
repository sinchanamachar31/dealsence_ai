import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from '../../App';

const enterprise = { id: 21, company_name: 'Flow Test Enterprise', monthly_budget: 50000 };
const listing = {
  id: 9,
  sim_creator_id: 902,
  creator_handle: '@flow.creator',
  creator_name: 'Flow Creator',
  niche: 'Healthy Food & Nutrition',
  followers: 12000,
  engagement_rate: 0.045,
  total_comments_tracked: 4,
  high_intent_comments: 2,
  audience_demand_score: 38,
  promotion_fit_score: 68,
  recommended_fee: 500,
  available_for_promo: true,
  promotion_status: 'available',
  enterprise_id: null,
  promotion_id: null,
};

test('enterprise creates a promotion and assigns a creator through API requests', async () => {
  try {
    window.localStorage.setItem('dealsense.demo-session', JSON.stringify({
      role: 'enterprise',
      enterpriseId: enterprise.id,
      entityName: enterprise.company_name,
    }));
  } catch (error) {
    throw new Error('Test storage is unavailable.');
  }
  window.history.replaceState({}, '', '/enterprise/promotions');

  const promotions = [];
  const creatorRows = [{ ...listing }];
  const requests = [];
  global.fetch = jest.fn(async (url, options = {}) => {
    const path = String(url).replace('http://127.0.0.1:8000', '');
    const method = options.method || 'GET';
    requests.push({ path, method, body: options.body ? JSON.parse(options.body) : null });

    if (path === '/api/accounts/core/session') return {ok:true,json:async()=>({csrf:'test'})};
    if (path === '/api/enterprise/enterprises') {
      return { ok: true, json: async () => [enterprise] };
    }
    if (path.startsWith('/api/enterprise/promotions') && method === 'GET') {
      return { ok: true, json: async () => promotions };
    }
    if (path === '/api/enterprise/promotions' && method === 'POST') {
      const newPromotion = { ...JSON.parse(options.body), id: 44 };
      promotions.push(newPromotion);
      return { ok: true, json: async () => newPromotion };
    }
    if (path.startsWith('/api/enterprise/creators') && method === 'GET') {
      return { ok: true, json: async () => creatorRows };
    }
    if (path === `/api/enterprise/creators/${listing.sim_creator_id}/assign-promotion`) {
      const body = JSON.parse(options.body);
      Object.assign(creatorRows[0], {
        enterprise_id: body.enterprise_id,
        promotion_id: body.promotion_id,
        recommended_fee: body.proposed_fee,
        promotion_status: body.promotion_status,
        available_for_promo: false,
      });
      return { ok: true, json: async () => ({ message: 'Creator promotion updated', listing: creatorRows[0] }) };
    }
    throw new Error(`Unexpected request: ${method} ${path}`);
  });

  render(<App />);
  expect(await screen.findByRole('heading', { name: 'Products and promotions' })).toBeInTheDocument();

  fireEvent.change(screen.getByRole('textbox', { name: 'Promotion title' }), { target: { value: 'Flow Launch' } });
  fireEvent.change(screen.getByRole('textbox', { name: 'Product name' }), { target: { value: 'Flow Product' } });
  fireEvent.change(screen.getByRole('textbox', { name: 'Category' }), { target: { value: 'Healthy Food & Nutrition' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create promotion' }));

  await waitFor(() => expect(promotions).toHaveLength(1));
  expect(requests.find((request) => request.method === 'POST' && request.path === '/api/enterprise/promotions').body)
    .toMatchObject({ enterprise_id: enterprise.id, title: 'Flow Launch', product_name: 'Flow Product' });

  fireEvent.click(screen.getByRole('link', { name: 'Find creators' }));
  expect(await screen.findByText('Flow Creator')).toBeInTheDocument();
  fireEvent.click(await screen.findByRole('button', { name: 'Assign promotion' }));
  const dialog = await screen.findByRole('dialog');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Assign promotion' }));

  await waitFor(() => {
    expect(creatorRows[0].promotion_status).toBe('proposed');
  });
  expect(requests.find((request) => request.method === 'POST' && request.path.endsWith('/assign-promotion')).body)
    .toMatchObject({
      enterprise_id: enterprise.id,
      promotion_id: 44,
      promotion_status: 'proposed',
    });
});
