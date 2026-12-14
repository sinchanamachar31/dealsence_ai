export const DEFAULT_PRODUCT_BRIEF = {
  product_name: 'GlowVeda Vitamin C Serum',
  product_category: 'Clean Skincare & Beauty',
  product_description: 'Natural vitamin C glow serum formulated for sensitive skin with plant botanicals.',
  brand_name: 'GlowVeda',
  target_customer_age: '18-34',
  target_customer_gender: 'all',
  target_customer_interests: 'skincare, clean beauty, dermatology tips',
  target_location: 'India',
  marketing_budget: 50000,
  campaign_objective: 'Brand Awareness',
};

export const PRODUCT_PRESETS = [
  {
    label: 'Skincare Serum',
    brief: { ...DEFAULT_PRODUCT_BRIEF },
  },
  {
    label: 'Home Fitness Gear',
    brief: {
      product_name: 'PulseCore Resistance Kit',
      product_category: 'Home Fitness & Strength',
      product_description: 'Compact home workout resistance bands and mobility trainer for daily strength training.',
      brand_name: 'PulseCore',
      target_customer_age: '18-34',
      target_customer_gender: 'all',
      target_customer_interests: 'home workout, strength training, nutrition',
      target_location: 'India',
      marketing_budget: 60000,
      campaign_objective: 'Sales & Conversions',
    },
  },
  {
    label: 'Student Tech Setup',
    brief: {
      product_name: 'DeskZen Mechanical Hub',
      product_category: 'Tech & Student Productivity',
      product_description: 'Ergonomic USB-C laptop dock and study desk lighting bar for college students and creators.',
      brand_name: 'DeskZen',
      target_customer_age: '18-24',
      target_customer_gender: 'all',
      target_customer_interests: 'desk setup, study tech, productivity',
      target_location: 'India',
      marketing_budget: 45000,
      campaign_objective: 'Brand Awareness',
    },
  },
];

export function toProductPayload(brief) {
  const interests = Array.isArray(brief.target_customer_interests)
    ? brief.target_customer_interests
    : String(brief.target_customer_interests || '')
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean);

  const rawBudget = brief.marketing_budget === '' || brief.marketing_budget === null || brief.marketing_budget === undefined
    ? null
    : Number(brief.marketing_budget);

  return {
    product_name: String(brief.product_name || '').trim(),
    product_category: String(brief.product_category || '').trim(),
    product_description: String(brief.product_description || '').trim(),
    brand_name: String(brief.brand_name || 'Generic').trim() || 'Generic',
    target_customer_age: String(brief.target_customer_age || '18-34').trim() || '18-34',
    target_customer_gender: String(brief.target_customer_gender || 'all').trim() || 'all',
    target_customer_interests: interests,
    target_location: String(brief.target_location || 'India').trim() || 'India',
    marketing_budget: Number.isFinite(rawBudget) && rawBudget > 0 ? rawBudget : null,
    campaign_objective: String(brief.campaign_objective || 'Brand Awareness').trim() || 'Brand Awareness',
  };
}

export function formatScore(value, decimals = 1, suffix = '') {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
    return 'N/A';
  }
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return 'N/A';
  }
  const fixed = decimals === 0 ? Math.round(num).toString() : num.toFixed(decimals).replace(/\.0$/, '');
  return `${fixed}${suffix}`;
}

export function formatNumber(value) {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
    return 'N/A';
  }
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return 'N/A';
  }
  return Math.round(num).toLocaleString('en-IN');
}

export function formatCompactCount(value) {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
    return 'N/A';
  }
  const count = Number(value);
  if (!Number.isFinite(count)) {
    return 'N/A';
  }
  if (count >= 1000000) {
    return `${(count / 1000000).toFixed(count >= 10000000 ? 0 : 1).replace(/\.0$/, '')}M`;
  }
  if (count >= 1000) {
    return `${(count / 1000).toFixed(count >= 10000 ? 0 : 1).replace(/\.0$/, '')}K`;
  }
  return String(Math.round(count));
}

export function formatCurrencyInr(value) {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
    return 'N/A';
  }
  const num = Number(value);
  if (!Number.isFinite(num)) {
    return 'N/A';
  }
  return `₹${Math.round(num).toLocaleString('en-IN')}`;
}

export function getDataOriginMeta(item = {}) {
  const dst = String(item.data_source_type || '').trim().toUpperCase();
  const ds = String(item.data_source || '').trim().toLowerCase();
  const cs = String(item.candidate_source || '').trim().toLowerCase();

  if (dst === 'REAL' || dst === 'EXTERNAL_API' || ds === 'observed' || ds === 'observed_instagram') {
    return { label: 'OBSERVED', tone: 'observed' };
  }
  if (dst === 'SIMULATED' || ds === 'simulated_instagram' || cs === 'instagram_backend') {
    return { label: 'SIMULATED INSTAGRAM', tone: 'simulated' };
  }
  if (dst === 'SYNTHETIC' || ds === 'synthetic' || cs === 'synthetic_dataset') {
    return { label: 'SYNTHETIC', tone: 'synthetic' };
  }
  return { label: 'N/A', tone: 'neutral' };
}

export function getRiskTone(riskLevel = '') {
  const text = String(riskLevel || '').toLowerCase();
  if (text.includes('low risk')) return 'low';
  if (text.includes('moderate')) return 'moderate';
  if (text.includes('high') || text.includes('caution')) return 'high';
  return 'neutral';
}

export function creatorReference(creator) {
  return creator?.id != null ? 'ig_sim_' + creator.id : (creator?.handle || '');
}

export function resolveAiCreatorAvatar(creators = [], item = null) {
  if (!item || typeof item !== 'object') return null;
  const normalizeHandle = (handle) => String(handle || '').trim().replace(/^@/, '').toLowerCase();
  const rawHandle = normalizeHandle(item.instagram_handle || item.handle);
  const simulatedId = /^ig_sim_(\d+)$/.exec(String(item.influencer_id || ''))?.[1];
  const stableId = item.external_creator_id ?? simulatedId;
  const matched = creators.find((creator) => {
    if (!creator || creator.is_active === false) return false;
    if (stableId != null) return String(creator.id) === String(stableId);
    return Boolean(rawHandle && normalizeHandle(creator.handle) === rawHandle);
  });
  if (matched) return matched;
  if (item.avatar_url) {
    return {
      id: stableId ?? item.influencer_id,
      handle: item.instagram_handle || item.handle || '',
      display_name: item.name || item.display_name || item.instagram_handle || item.handle || '',
      avatar_url: item.avatar_url,
    };
  }
  return null;
}
