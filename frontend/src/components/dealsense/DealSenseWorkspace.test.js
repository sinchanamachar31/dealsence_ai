import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../../App';
import { resolveAiCreatorAvatar } from './dsFormatters';

const MOCK_CREATORS = [
  {
    id: 2,
    handle: '@kiara.in.daylight',
    display_name: 'Kiara Sethi',
    niche: 'Clean Skincare & Beauty',
    follower_count: 42000,
    engagement_rate: 4.1,
    is_demo_creator: true,
    avatar_url: '/static/media/avatars/creator_2_kiara_in_daylight.jpg',
    bio: 'Skincare routines',
  },
  {
    id: 4,
    handle: '@vihaan.oneport',
    display_name: 'Kabir DeskSetup',
    niche: 'Tech & Student Productivity',
    follower_count: 35000,
    engagement_rate: 3.8,
    is_demo_creator: true,
    avatar_url: '',
    bio: 'Desk gear reviews',
  },
];

function mockResponse(data) {
  return Promise.resolve({
    ok: true,
    json: async () => data,
  });
}

beforeEach(() => {
  window.localStorage.clear();
  window.history.replaceState(null, '', '/');
  jest.spyOn(window, 'scrollTo').mockImplementation(() => {});
  global.fetch = jest.fn((url) => {
    const u = String(url);
    if (u.includes('/api/sim/feed')) return mockResponse({ items: [], has_more: false });
    if (u.includes('/api/sim/stats')) return mockResponse({ active_creators: 100 });
    if (u.includes('/api/sim/spotlight')) return mockResponse([]);
    if (u.includes('/api/sim/creators')) return mockResponse(MOCK_CREATORS);
    if (u.includes('/api/instagram/health')) {
      return mockResponse({
        status: 'ok',
        instagram_creators: 120,
        engine_initialized: true,
        dataset_influencers: 1200,
      });
    }
    if (u.includes('/api/instagram/recommend')) {
      return mockResponse({
        product: 'GlowVeda Vitamin C Serum',
        category: 'Clean Skincare & Beauty',
        candidate_source: 'combined',
        instagram_candidates_evaluated: 120,
        total_candidates_evaluated: 1320,
        recommendations_count: 2,
        recommendation_basis: 'discovery_only',
        authorized_demand_evidence: false,
        product_nlp_summary: {
          primary_influencer_niche: 'Beauty & Skincare',
          related_niches: ['Fashion & Lifestyle'],
          extracted_keywords: ['vitamin', 'serum', 'skincare'],
          campaign_objective: 'Brand Awareness',
          target_demographics: { age_group: '18-34', gender: 'all', location: 'India' },
          recommended_influencer_tier: 'micro',
          active_matching_mode: 'hybrid',
          semantic_model_status: 'loaded_local_dir',
        },
        recommendations: [
          {
            influencer_id: 'ig_sim_2',
            candidate_source: 'instagram_backend',
            data_source_type: 'SIMULATED',
            data_source: 'simulated_instagram',
            instagram_handle: '@kiara.in.daylight',
            name: 'Kiara Sethi',
            content_niche: 'Clean Skincare & Beauty',
            followers: 42000,
            follower_tier: 'micro',
            engagement_rate: 3.85,
            match_score: 84.5,
            niche_score: 88.0,
            audience_score: 90.0,
            engagement_score: 80.0,
            budget_score: 75.0,
            location_score: 85.0,
            semantic_similarity: 0.62,
            tfidf_similarity: 0.44,
            estimated_collaboration_cost: 41500,
            price_is_estimated: true,
            evidence_confidence_score: 91.0,
            reason: 'Strong niche and skincare audience alignment.',
            trust_radar: { risk_level: 'Moderate Attention (Partial Telemetry)', evidence_confidence_score: 91.0 },
            match_autopsy: { primary_drivers: ['Niche Similarity +26.4'], score_penalties: [], counterfactual_insight: 'Verify rate card' },
          },
          {
            influencer_id: 'inf_2113',
            candidate_source: 'synthetic_dataset',
            data_source_type: 'SYNTHETIC',
            data_source: 'synthetic',
            instagram_handle: '@neha_59_1113',
            name: 'Neha Chopra',
            content_niche: 'Beauty & Skincare',
            followers: 42110,
            follower_tier: 'micro',
            engagement_rate: 4.43,
            match_score: 91.0,
            niche_score: 72.8,
            audience_score: 100.0,
            engagement_score: 94.3,
            budget_score: 96.9,
            location_score: 95.0,
            semantic_similarity: 0.52,
            tfidf_similarity: 0.40,
            estimated_collaboration_cost: 24000,
            price_is_estimated: false,
            cost_estimation_basis: 'Verified rate card',
            evidence_confidence_score: 100.0,
            reason: 'Top match (Beauty & Skincare).',
            trust_radar: { risk_level: 'Low Risk (High Evidence Completeness)', evidence_confidence_score: 100.0 },
            match_autopsy: { primary_drivers: ['Audience Fit +25.0'], score_penalties: [], counterfactual_insight: 'Balanced' },
          },
        ],
      });
    }
    if (u.includes('/performance-intelligence')) {
      const singleEval = {
        rank: 1,
        influencer_id: 'ig_sim_2',
        instagram_handle: '@kiara.in.daylight',
        name: 'Kiara Sethi',
        content_niche: 'Clean Skincare & Beauty',
        follower_tier: 'micro',
        followers: 42000,
        candidate_source: 'instagram_backend',
        data_source_type: 'SIMULATED',
        data_source: 'simulated_instagram',
        overall_performance_score: 73.97,
        performance_band: 'Solid Performance Fit',
        component_scores: {
          historical_engagement_score: 66.55,
          audience_quality_score: 73.42,
          content_relevance_score: 69.3,
          consistency_score: null,
          estimated_reach_score: 82.64,
          data_quality_score: 93.33,
        },
        weights_used: {
          historical_engagement: 0.24,
          audience_quality: 0.24,
          content_relevance: 0.29,
          estimated_reach: 0.12,
          data_quality: 0.11,
        },
        excluded_components: { consistency: 'insufficient_post_history' },
        metrics: {
          historical_engagement: { provenance: 'calculated', effective_engagement_rate: 3.85, tier_benchmark_er: 3.0 },
          audience_quality: { provenance: 'calculated', quality_band: 'Moderate Audience Quality', observed_signals_count: 8, unknown_signals_count: 1 },
          content_relevance: { provenance: 'calculated', score: 69.3, matching_mode: 'hybrid', status: 'available' },
          consistency: { provenance: 'unavailable', score: null, post_count_evaluated: 1 },
          estimated_reach: { provenance: 'simulated', estimated_reach_midpoint: 42874, estimated_reach_range: { min: 36443, max: 49305 }, reach_method: 'observed_historical_views' },
          expected_interactions: { provenance: 'estimated', expected_total_interactions: 1500, expected_likes: 1450, expected_comments: 50 },
          estimated_campaign_roi: { status: 'insufficient_data', missing_inputs: ['average_order_value (> 0)'], disclaimer: 'Scenario only.' },
          confidence_and_data_quality: { data_quality_score: 93.33, confidence_score: 88.0, confidence_level: 'high', profile_completeness: 'high', data_freshness: 'Instagram Backend (Simulated)', missing_core_fields: [], metric_provenance: {} },
        },
        trust_radar_context: { anomaly_status: 'Normal Pattern' },
        summary: { highlights: ['Healthy engagement'], caveats: ['Consistency excluded'] },
        disclaimer: 'Performance intelligence disclaimer.',
      };
      if (u.includes('/creators/')) {
        return mockResponse(singleEval);
      }
      return mockResponse({
        candidate_source: 'instagram_backend',
        total_candidates_evaluated: 1,
        returned_count: 1,
        instagram_candidates_count: 1,
        synthetic_candidates_count: 0,
        results: [singleEval],
      });
    }
    if (u.includes('/analyze')) {
      return mockResponse({
        creator: {
          influencer_id: 'ig_sim_2',
          instagram_handle: '@kiara.in.daylight',
          name: 'Kiara Sethi',
          content_niche: 'Clean Skincare & Beauty',
          followers: 42000,
          candidate_source: 'instagram_backend',
          data_source_type: 'SIMULATED',
        },
        predicted_performance_score: 73.87,
        profile_analysis: {
          influencer_quality_score: 75.5,
          engagement_status: 'Healthy Engagement',
          calculated_er: 3.85,
          tier_benchmark_er: 3.0,
          estimated_collaboration_price: 41500,
          discovery_tags: ['High-ROI Micro Creator'],
          trust_radar: {
            evidence_confidence_score: 91.0,
            is_verified: false,
            data_freshness: 'Instagram Backend (Simulated)',
            missing_fields: ['fake_followers_pct'],
            anomaly_flags: ['Reported ER differs from calculated ER'],
            anomaly_risk_score: 12.0,
            anomaly_status: 'Normal Pattern',
            price_is_estimated: true,
            risk_level: 'Moderate Attention (Partial Telemetry)',
            anomaly_disclaimer: 'Manual review only.',
          },
          anomaly_analysis: {
            statistical_signals: {
              tier_robust_z: { engagement_rate: 0.4, comment_to_like_ratio: -1.1, view_to_follower_ratio: 0.9 },
              isolation_forest_outlier: false,
            },
          },
        },
        audience_quality: {
          quality_band: 'Moderate Audience Quality',
          observed_signals_count: 8,
          unknown_signals_count: 1,
          unknown_signals: ['fake_followers_pct'],
          scores: {
            audience_authenticity: 42.0,
            audience_engagement_quality: 78.5,
            audience_consistency: 84.8,
            audience_demographic_completeness: 94.0,
            overall_audience_quality: 69.3,
          },
          signal_breakdown: {
            fake_followers_pct: { value: null, status: 'unknown' },
            like_to_comment_ratio: { likes_per_comment: 1200, status: 'very_low_comment_share' },
            audience_location: { value: 'India' },
            audience_age: { status: 'available' },
            audience_gender: { status: 'available' },
          },
          explanations: { strengths: ['Balanced reach'], observations: [], unknown_notes: ['Fake followers unknown'] },
          disclaimer: 'Heuristic audience quality indicator.',
        },
      });
    }
    if (u.includes('/api/instagram/compare')) {
      return mockResponse({
        influencer_a: { handle: '@kiara.in.daylight', tier: 'micro', match_score: 79.9, cost: 41500, price_is_estimated: true, trust_risk_level: 'Moderate Attention' },
        influencer_b: { handle: '@vihaan.oneport', tier: 'micro', match_score: 57.5, cost: 36500, price_is_estimated: true, trust_risk_level: 'Moderate Attention' },
        comparison_verdict: '@kiara.in.daylight ranked higher by +22.4 points',
        component_differences: { niche_diff: 61.0, audience_diff: 0.0, engagement_diff: -4.4, budget_diff: 0.0, location_diff: 0.0 },
        differentiating_factors: ['@kiara.in.daylight has stronger niche relevance (+61.0)'],
        product_evaluated: 'GlowVeda Vitamin C Serum',
        candidate_source: 'combined',
      });
    }
    if (u.includes('/api/instagram/optimize-campaign')) {
      return mockResponse({
        status: 'optimized',
        candidate_source: 'combined',
        product: 'GlowVeda Vitamin C Serum',
        campaign_objective: 'balanced_campaign',
        selected_count: 1,
        total_budget: 80000,
        total_allocated_budget: 24000,
        remaining_budget: 56000,
        budget_utilization_pct: 30.0,
        objective_score: 87.1,
        tier_distribution: { micro: 1 },
        plan_explanation: 'Optimized 1 creator allocating ₹24,000 of ₹80,000.',
        warnings: [],
        trust_warnings: [],
        estimated_campaign_metrics: {
          prediction_type: 'EXPERIMENTAL_HEURISTIC_ESTIMATE',
          estimated_organic_reach_range: { min: 10000, max: 20000 },
          estimated_interactions_range: { min: 1200, max: 2000 },
          actual_roi_and_conversions: 'CANNOT_ACCURATELY_PREDICT',
          disclaimer: 'Heuristic ranges only.',
        },
        influencer_allocations: [
          {
            influencer_id: 'inf_2113',
            candidate_source: 'synthetic_dataset',
            instagram_handle: '@neha_59_1113',
            name: 'Neha Chopra',
            content_niche: 'Beauty & Skincare',
            follower_tier: 'micro',
            followers: 42110,
            engagement_rate: 4.43,
            allocated_budget: 24000,
            budget_share_pct: 30.0,
            recommendation_score: 88.3,
            semantic_similarity: 0.52,
            tfidf_similarity: 0.4,
            price_is_estimated: false,
            cost_estimation_basis: 'Verified rate card',
            selection_reason: 'Selected for balanced campaign utility.',
            trust_risk: { risk_level: 'Low Risk (High Evidence Completeness)', anomaly_status: 'Normal Pattern', anomaly_risk_score: 0.0, evidence_confidence_score: 100.0 },
          },
        ],
        alternative_combinations: [],
      });
    }
    return mockResponse({});
  });
});

afterEach(() => {
  jest.restoreAllMocks();
});

test('preserves existing Instagram navigation and integrates all 5 DealSense AI sub-tabs', async () => {
  render(<App />);

  // Existing Instagram navigation & Home Feed preserved
  expect(screen.getAllByRole('link', { name: 'Home' })[0]).toBeInTheDocument();
  expect(screen.getAllByRole('link', { name: 'Explore' }).length).toBeGreaterThan(0);
  expect(await screen.findByRole('heading', { name: 'Home' })).toBeInTheDocument();

  // The Community points to the new public site. The accepted workspace URL still works.
  fireEvent.click(screen.getAllByRole('link', { name: 'DealSense AI' })[0]);
  expect(await screen.findByRole('heading', { name: /Find the right audience/i })).toBeInTheDocument();
  window.history.pushState(null, '', '/ai');
  fireEvent(window, new PopStateEvent('popstate'));
  expect(await screen.findByRole('heading', { name: /Creator Intelligence/i })).toBeInTheDocument();

  // 1. Recommendations
  fireEvent.click(await screen.findByRole('button', { name: 'Find Recommended Creators' }));
  expect(await screen.findByText('@neha_59_1113')).toBeInTheDocument();
  expect(screen.getByText('Discovery only.')).toBeInTheDocument();
  expect(screen.getByText('SIMULATED INSTAGRAM')).toBeInTheDocument();
  expect(screen.getByText('SYNTHETIC')).toBeInTheDocument();
  const simulated = screen.getByText('SIMULATED INSTAGRAM').closest('article');
  const synthetic = screen.getByText('SYNTHETIC').closest('article');
  expect(simulated.querySelector('img')).toHaveAttribute('src', expect.stringContaining('/avatars/creator_2_kiara_in_daylight.jpg'));
  expect(synthetic.querySelector('img')).toBeNull();

  // 2. Performance Intelligence (with N/A for excluded consistency & missing ROI)
  fireEvent.click(screen.getByRole('tab', { name: /2\. Performance Intelligence/i }));
  fireEvent.click(screen.getByRole('button', { name: 'Run Performance Intelligence' }));
  expect(await screen.findByText(/Solid Performance Fit/i)).toBeInTheDocument();
  expect(screen.getAllByText('N/A').length).toBeGreaterThan(0);

  // 3. Trust Radar (auto-runs audit when creator handle is selected)
  fireEvent.click(screen.getByRole('tab', { name: /3\. Trust Radar/i }));
  expect(await screen.findByText(/Moderate Attention/i)).toBeInTheDocument();
  await waitFor(() => expect(screen.getByText(/Reported ER differs from calculated ER/i)).toBeInTheDocument());

  // 4. Creator Comparison
  fireEvent.click(screen.getByRole('tab', { name: /4\. Creator Comparison/i }));
  fireEvent.click(screen.getByRole('button', { name: 'Compare Creators' }));
  expect(await screen.findByText('@kiara.in.daylight ranked higher by +22.4 points')).toBeInTheDocument();

  // 5. Campaign Optimizer
  fireEvent.click(screen.getByRole('tab', { name: /5\. Campaign Optimizer/i }));
  fireEvent.click(screen.getByRole('button', { name: 'Optimize Campaign Budget' }));
  expect(await screen.findByText(/CANNOT_ACCURATELY_PREDICT/i)).toBeInTheDocument();
});

test('recommendations support source filters, niche filter, search, pagination, and N/A missing values', async () => {
  const baseFetch = global.fetch;
  global.fetch = jest.fn((url, options) => {
    const u = String(url);
    if (u.includes('/api/instagram/recommend')) {
      const body = JSON.parse(options?.body || '{}');
      const src = body.candidate_source || 'combined';
      const page = body.page || 1;
      const items = [
        {
          rank: page === 2 ? 21 : 1,
          influencer_id: src === 'synthetic_dataset' ? 'inf_2113' : 'ig_sim_2',
          candidate_source: src === 'synthetic_dataset' ? 'synthetic_dataset' : 'instagram_backend',
          data_source_type: src === 'synthetic_dataset' ? 'SYNTHETIC' : 'SIMULATED',
          data_source: src === 'synthetic_dataset' ? 'synthetic' : 'simulated_instagram',
          is_synthetic: src === 'synthetic_dataset',
          instagram_handle: src === 'synthetic_dataset' ? '@neha_59_1113' : '@kiara.in.daylight',
          name: src === 'synthetic_dataset' ? 'Neha Chopra' : 'Kiara Sethi',
          content_niche: 'Beauty & Skincare',
          followers: 42000,
          follower_tier: 'micro',
          engagement_rate: 4.1,
          average_views: null,
          audience_information: { location: null },
          match_score: 88.5,
          niche_score: 85.0,
          audience_score: 90.0,
          engagement_score: 82.0,
          budget_score: 80.0,
          location_score: 85.0,
          semantic_similarity: 0.6,
          tfidf_similarity: 0.4,
          estimated_collaboration_cost: null,
          price_is_estimated: true,
          evidence_confidence_score: 90.0,
          reason: 'Matched creator.',
          trust_radar: { risk_level: 'Low Risk', evidence_confidence_score: 90.0 },
          match_autopsy: { primary_drivers: ['Niche +25'], score_penalties: [] },
        },
      ];
      return mockResponse({
        product: 'GlowVeda Vitamin C Serum',
        category: 'Clean Skincare & Beauty',
        candidate_source: src,
        instagram_candidates_evaluated: src === 'synthetic_dataset' ? 0 : 120,
        synthetic_candidates_evaluated: src === 'instagram_backend' ? 0 : 1200,
        total_candidates_evaluated: src === 'combined' ? 1320 : src === 'instagram_backend' ? 120 : 1200,
        total_eligible: 40,
        page,
        page_size: body.page_size || 20,
        total_pages: 2,
        recommendations_count: items.length,
        pool_summary: {
          total_before_dedup: 1320,
          combined_count: 1320,
          duplicate_count: 0,
          source_counts: {
            simulated_instagram: src === 'synthetic_dataset' ? 0 : 120,
            synthetic: src === 'instagram_backend' ? 0 : 1200,
          },
          eligible_source_counts: { simulated_instagram: 10, synthetic: 30 },
        },
        available_niches: ['Beauty & Skincare', 'Technology & Gadgets'],
        product_nlp_summary: {
          primary_influencer_niche: 'Beauty & Skincare',
          related_niches: [],
          extracted_keywords: ['serum'],
          campaign_objective: 'Brand Awareness',
          target_demographics: { age_group: '18-34', gender: 'all', location: 'India' },
          active_matching_mode: 'hybrid',
          semantic_model_status: 'loaded_local_dir',
        },
        recommendations: items,
      });
    }
    return baseFetch(url, options);
  });

  render(<App />);
  window.history.pushState(null, '', '/ai');
  fireEvent(window, new PopStateEvent('popstate'));

  expect(await screen.findByText('@kiara.in.daylight')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'All Sources' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Simulated Instagram' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Synthetic' })).toBeInTheDocument();
  expect(screen.getAllByText('N/A').length).toBeGreaterThan(0);

  // Switch source filter to Synthetic
  fireEvent.click(screen.getByRole('button', { name: 'Synthetic' }));
  expect(await screen.findByText('@neha_59_1113')).toBeInTheDocument();

  // Filter by niche & navigate to page 2
  fireEvent.change(screen.getByLabelText('Niche Filter'), {
    target: { value: 'Beauty & Skincare' },
  });
  await waitFor(() => {
    expect(screen.getAllByRole('button', { name: 'Next' })[0]).not.toBeDisabled();
  });
  fireEvent.click(screen.getAllByRole('button', { name: 'Next' })[0]);
  expect(await screen.findByText('#21')).toBeInTheDocument();
});

test('uses the stable creator ID ahead of a conflicting handle for portraits', () => {
  const roster = [MOCK_CREATORS[1], MOCK_CREATORS[0]];
  expect(resolveAiCreatorAvatar(roster, { influencer_id: 'ig_sim_2', instagram_handle: 'vihaan.oneport' })).toBe(MOCK_CREATORS[0]);
  expect(resolveAiCreatorAvatar(roster, { influencer_id: 'ig_sim_99', instagram_handle: 'vihaan.oneport' })).toBeNull();
  expect(resolveAiCreatorAvatar(roster, { handle: 'KIARA.IN.DAYLIGHT' })).toBe(MOCK_CREATORS[0]);
});
