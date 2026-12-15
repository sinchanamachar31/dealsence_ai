import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../../App';

test.each([false, true])('creator can only accept an assigned offer in legacy mode (audience runtime %s)', async (restricted) => {
  const creatorId = 702;
  const listing = {
    sim_creator_id: creatorId,
    creator_handle: '@offer.creator',
    creator_name: 'Offer Creator',
    promotion_id: 91,
    enterprise_id: 31,
    promotion_status: 'assigned',
    recommended_fee: 1200,
    available_for_promo: false,
  };
  const requests = [];

  try {
    window.localStorage.setItem('dealsense.demo-session', JSON.stringify({
      role: 'creator',
      creatorId,
      creatorHandle: '@offer.creator',
      entityName: 'Offer Creator',
    }));
  } catch (error) {
    throw new Error('Test storage is unavailable.');
  }
  window.history.replaceState({}, '', '/creator/offers');
  global.fetch = jest.fn(async (url, options = {}) => {
    const path = String(url).replace('http://127.0.0.1:8000', '');
    const method = options.method || 'GET';
    requests.push({ path, method, body: options.body ? JSON.parse(options.body) : null });

    if (path === '/api/enterprise/assignments') return {ok:true,json:async()=>[]};
    if (path === '/health') return {ok:true, json:async()=>({status:'ok', audience_runtime:restricted})};
    if (path.startsWith('/api/enterprise/creators')) {
      return { ok: true, json: async () => [listing] };
    }
    if (path === '/api/enterprise/promotions') {
      return {
        ok: true,
        json: async () => [{
          id: 91,
          title: 'Audience Launch',
          product_name: 'Daily Oats',
          category: 'Healthy Food & Nutrition',
          compensation_model: 'hybrid',
          commission_pct: 8,
        }],
      };
    }
    if (path === '/api/enterprise/enterprises') {
      return { ok: true, json: async () => [{ id: 31, company_name: 'Everyday Foods' }] };
    }
    if (path === `/api/creator/${creatorId}/respond` && method === 'POST') {
      listing.promotion_status = 'accepted';
      return {
        ok: true,
        json: async () => ({
          sim_creator_id: creatorId,
          promotion_id: 91,
          promotion_status: listing.promotion_status,
          available_for_promo: false,
        }),
      };
    }
    throw new Error(`Unexpected request: ${method} ${path}`);
  });

  render(<App />);
  expect(await screen.findByRole('heading', { name: 'Promotion offers' })).toBeInTheDocument();
  if (restricted) {
    expect(await screen.findByText(/No visible offers/)).toBeInTheDocument();
    expect(screen.queryByText('Audience Launch')).not.toBeInTheDocument();
    expect(requests.some(r=>r.path==='/api/enterprise/promotions')).toBe(false);
    expect(screen.queryByRole('button', {name:'Accept'})).not.toBeInTheDocument();
    expect(requests.some(r=>r.method==='POST')).toBe(false);
    return;
  }
  expect(await screen.findByText('Audience Launch')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Accept' }));

  await waitFor(() => {
    expect(requests.some((request) => (
      request.method === 'POST'
      && request.path === `/api/creator/${creatorId}/respond`
      && request.body.response === 'accept'
    ))).toBe(true);
  });
  await waitFor(() => {
    expect(requests.filter((request) => (
      request.method === 'GET' && request.path.startsWith('/api/enterprise/creators')
    )).length).toBeGreaterThan(1);
  });
  expect(await screen.findByLabelText('Offer status: accepted')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Accept' })).toBeDisabled();
});
