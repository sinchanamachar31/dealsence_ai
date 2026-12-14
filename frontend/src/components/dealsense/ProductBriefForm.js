import React from 'react';
import { PRODUCT_PRESETS } from './dsFormatters';

function ProductBriefForm({
  brief,
  onChange,
  showBudget = true,
  showAudience = true,
  compact = false,
}) {
  const updateField = (field, value) => {
    onChange({ ...brief, [field]: value });
  };

  return (
    <div className="ds-field--full">
      <div className="ds-card-header" style={{ marginBottom: 12 }}>
        <div>
          <span className="sim-eyebrow">PRODUCT & CAMPAIGN BRIEF</span>
          <h3>Campaign Target Details</h3>
        </div>
        <div className="ds-preset-row" aria-label="Sample campaign presets">
          <span className="ds-muted">Presets:</span>
          {PRODUCT_PRESETS.map((preset) => (
            <button
              key={preset.label}
              type="button"
              className="ds-chip-btn"
              onClick={() => onChange({ ...preset.brief })}
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      <div className={compact ? 'ds-form-grid ds-form-grid--2' : 'ds-form-grid'}>
        <div className="ds-field">
          <label htmlFor="ds-product-name">Product Name *</label>
          <input
            id="ds-product-name"
            type="text"
            value={brief.product_name}
            onChange={(e) => updateField('product_name', e.target.value)}
            placeholder="e.g. GlowVeda Vitamin C Serum"
            required
          />
        </div>

        <div className="ds-field">
          <label htmlFor="ds-product-category">Product Category *</label>
          <input
            id="ds-product-category"
            type="text"
            value={brief.product_category}
            onChange={(e) => updateField('product_category', e.target.value)}
            placeholder="e.g. Clean Skincare & Beauty"
            required
          />
        </div>

        <div className="ds-field">
          <label htmlFor="ds-brand-name">Brand Name</label>
          <input
            id="ds-brand-name"
            type="text"
            value={brief.brand_name}
            onChange={(e) => updateField('brand_name', e.target.value)}
            placeholder="e.g. GlowVeda"
          />
        </div>

        <div className="ds-field ds-field--full">
          <label htmlFor="ds-product-desc">Product Description *</label>
          <textarea
            id="ds-product-desc"
            rows={2}
            value={brief.product_description}
            onChange={(e) => updateField('product_description', e.target.value)}
            placeholder="Describe key ingredients, use case, and target problem solved..."
            required
          />
        </div>

        {showAudience && (
          <>
            <div className="ds-field">
              <label htmlFor="ds-target-age">Target Age Group</label>
              <select
                id="ds-target-age"
                value={brief.target_customer_age}
                onChange={(e) => updateField('target_customer_age', e.target.value)}
              >
                <option value="13-17">13-17</option>
                <option value="18-24">18-24</option>
                <option value="18-34">18-34</option>
                <option value="25-34">25-34</option>
                <option value="35-44">35-44</option>
                <option value="45+">45+</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="ds-target-gender">Target Gender</label>
              <select
                id="ds-target-gender"
                value={brief.target_customer_gender}
                onChange={(e) => updateField('target_customer_gender', e.target.value)}
              >
                <option value="all">All</option>
                <option value="female">Female</option>
                <option value="male">Male</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="ds-target-location">Target Location</label>
              <input
                id="ds-target-location"
                type="text"
                value={brief.target_location}
                onChange={(e) => updateField('target_location', e.target.value)}
                placeholder="e.g. India, Mumbai, Bengaluru"
              />
            </div>

            <div className="ds-field ds-field--full">
              <label htmlFor="ds-target-interests">Target Audience Interests (comma-separated)</label>
              <input
                id="ds-target-interests"
                type="text"
                value={brief.target_customer_interests}
                onChange={(e) => updateField('target_customer_interests', e.target.value)}
                placeholder="e.g. skincare, clean beauty, home workout"
              />
            </div>
          </>
        )}

        {showBudget && (
          <>
            <div className="ds-field">
              <label htmlFor="ds-marketing-budget">Marketing Budget (₹ INR)</label>
              <input
                id="ds-marketing-budget"
                type="number"
                min="1"
                step="any"
                value={brief.marketing_budget}
                onChange={(e) => updateField('marketing_budget', e.target.value)}
                placeholder="e.g. 50000"
              />
            </div>

            <div className="ds-field">
              <label htmlFor="ds-campaign-objective">Campaign Objective</label>
              <select
                id="ds-campaign-objective"
                value={brief.campaign_objective}
                onChange={(e) => updateField('campaign_objective', e.target.value)}
              >
                <option value="Brand Awareness">Brand Awareness</option>
                <option value="Sales & Conversions">Sales &amp; Conversions</option>
                <option value="Audience Reach">Audience Reach</option>
                <option value="Product Launch">Product Launch</option>
              </select>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

export default ProductBriefForm;
