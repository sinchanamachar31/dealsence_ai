import {recordActivity} from '../../components/Activity';
import {Products} from '../../components/Comparisons';
import React, { useState } from 'react';
import { Button, TextField } from '@mui/material';
import { fetchCreatorRecommendations } from '../../api';
import ErrorBanner from '../../components/ErrorBanner';
import { InsightCard, PageIntro } from '../../components/PremiumUI';

const emptyBrief = {
  product_name: '',
  product_category: '',
  product_description: '',
  marketing_budget: 50000,
};

function briefPayload(brief) {
  return {
    ...brief,
    marketing_budget:Number(brief.marketing_budget),
    target_customer_age: '18-34',
    target_customer_gender: 'all',
    target_customer_interests: [],
    target_location: 'India',
    campaign_objective: 'Brand Awareness',
  };
}

export default function ProductComparisonPage() {
  const [a, setA] = useState({ ...emptyBrief, product_name: 'Skincare serum', product_category: 'Beauty', product_description: 'Gentle daily skincare serum.' });
  const [b, setB] = useState({ ...emptyBrief, product_name: 'Fitness bands', product_category: 'Fitness', product_description: 'Home resistance bands for beginner strength.' });
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const compare = async (event) => {
    event.preventDefault();
    setResult(null);
    setLoading(true);
    setError('');
    try {
      const [left, right] = await Promise.all([
        fetchCreatorRecommendations({
          product: briefPayload(a),
          candidate_source: 'instagram_backend',
          page_size: 10,
        }),
        fetchCreatorRecommendations({
          product: briefPayload(b),
          candidate_source: 'instagram_backend',
          page_size: 10,
        }),
      ]);
      recordActivity(2);
      const leftIds = new Set(left.recommendations.map((item) => item.influencer_id));
      const rightIds = new Set(right.recommendations.map((item) => item.influencer_id));
      setResult({
        left,
        right,
        overlap: left.recommendations.filter((item) => rightIds.has(item.influencer_id)),
        onlyLeft: left.recommendations.filter((item) => !rightIds.has(item.influencer_id)),
        onlyRight: right.recommendations.filter((item) => !leftIds.has(item.influencer_id)),
      });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setLoading(false);
    }
  };

  const field = (brief, setBrief, key, label, multiline = false) => (
    <TextField
      required disabled={loading} fullWidth
      label={label}
      value={brief[key]}
      multiline={multiline}
      minRows={multiline ? 3 : undefined}
      type={key === 'marketing_budget' ? 'number' : 'text'}
      onChange={({target}) => {setResult(null);setBrief({...brief,[key]:target.value});}}
    />
  );

  return (
    <>
      <PageIntro
        eyebrow="Session-based comparison"
        title="Compare campaign configurations"
        description="Compare the top ten matches for each brief. Select a creator to see how category and budget fit changed."
      />
      <form onSubmit={compare} className="premium-grid-2">
        <InsightCard title="Campaign A">
          <div className="premium-data-list">
            {field(a, setA, 'product_name', 'Product name')}
            {field(a, setA, 'product_category', 'Category')}
            {field(a, setA, 'product_description', 'Description', true)}
            {field(a, setA, 'marketing_budget', 'Budget')}
          </div>
        </InsightCard>
        <InsightCard title="Campaign B">
          <div className="premium-data-list">
            {field(b, setB, 'product_name', 'Product name')}
            {field(b, setB, 'product_category', 'Category')}
            {field(b, setB, 'product_description', 'Description', true)}
            {field(b, setB, 'marketing_budget', 'Budget')}
          </div>
        </InsightCard>
        <Button type="submit" variant="contained" disabled={loading}>
          {loading ? 'Comparing campaigns…' : 'Compare recommendations'}
        </Button>
      </form>
      <ErrorBanner error={error} />
      {result && <Products result={result}/>}
      {result && (
        <div className="premium-grid-3" style={{ marginTop: 18 }}>
          <InsightCard title="Shared creators" subtitle={`${result.overlap.length} creators appear in both rankings.`}>
            <div className="premium-data-list">
              {result.overlap.map((item) => <div className="premium-data-row" key={item.influencer_id}>
                <strong>{item.instagram_handle}</strong><span>{item.match_score?.toFixed(1)} match</span>
              </div>)}
              {!result.overlap.length && <p className="premium-panel__header">No overlap in the top 10.</p>}
            </div>
          </InsightCard>
          <InsightCard title="Campaign A unique" subtitle={`${result.onlyLeft.length} creators are unique to A.`}>
            <div className="premium-data-list">
              {result.onlyLeft.map((item) => <div className="premium-data-row" key={item.influencer_id}>
                <strong>{item.instagram_handle}</strong><span>#{item.rank}</span>
              </div>)}
            </div>
          </InsightCard>
          <InsightCard title="Campaign B unique" subtitle={`${result.onlyRight.length} creators are unique to B.`}>
            <div className="premium-data-list">
              {result.onlyRight.map((item) => <div className="premium-data-row" key={item.influencer_id}>
                <strong>{item.instagram_handle}</strong><span>#{item.rank}</span>
              </div>)}
            </div>
          </InsightCard>
        </div>
      )}
    </>
  );
}
