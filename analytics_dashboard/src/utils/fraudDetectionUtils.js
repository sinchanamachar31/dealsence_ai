/**
 * Transparent rule-based anomaly detection utilities for DealSense Analytics.
 * Operates strictly on simulated creator metrics.
 *
 * IMPORTANT: Anomalies indicate statistical or behavioral outliers requiring
 * human review — they never confirm or label a creator as fraudulent.
 */

export const RISK_THRESHOLDS = {
  highMin: 70,
  mediumMin: 40,
};

export function classifyRiskLevel(riskScore) {
  if (riskScore >= RISK_THRESHOLDS.highMin) {
    return 'High';
  }
  if (riskScore >= RISK_THRESHOLDS.mediumMin) {
    return 'Medium';
  }
  return 'Low';
}

/**
 * Evaluates a single simulated creator record using transparent rules.
 * Returns score (0-100), riskLevel, primary detectionReason, and triggered rules.
 */
export function evaluateCreatorRisk(creator) {
  const triggeredRules = [];
  let totalPoints = 0;

  // Rule 1: Estimated inorganic / fake follower percentage
  if (creator.fakeFollowerPct >= 30) {
    totalPoints += 35;
    triggeredRules.push({
      id: 'fake-followers-high',
      label: 'Elevated inorganic follower estimate',
      points: 35,
      measured: `${creator.fakeFollowerPct}%`,
      threshold: '≥ 30%',
      explanation:
        'Estimated share of inactive or bot-like follower accounts exceeds the 30% review threshold.',
    });
  } else if (creator.fakeFollowerPct >= 18) {
    totalPoints += 20;
    triggeredRules.push({
      id: 'fake-followers-med',
      label: 'Moderate inorganic follower estimate',
      points: 20,
      measured: `${creator.fakeFollowerPct}%`,
      threshold: '18%–29%',
      explanation:
        'Estimated inorganic follower share is moderately above typical organic creator ranges.',
    });
  } else if (creator.fakeFollowerPct >= 10) {
    totalPoints += 8;
    triggeredRules.push({
      id: 'fake-followers-low',
      label: 'Slightly elevated inactive follower estimate',
      points: 8,
      measured: `${creator.fakeFollowerPct}%`,
      threshold: '10%–17%',
      explanation:
        'Minor share of dormant or low-activity accounts detected within normal variance.',
    });
  }

  // Rule 2: Sudden engagement spike relative to historical baseline
  const baseline = creator.baselineEngagementRate || 1;
  const engagementSpikeRatio = Number(
    (creator.engagementRate / baseline).toFixed(2)
  );

  if (engagementSpikeRatio >= 2.2) {
    totalPoints += 25;
    triggeredRules.push({
      id: 'engagement-spike-high',
      label: 'Sudden engagement spike vs. baseline',
      points: 25,
      measured: `${creator.engagementRate.toFixed(1)}% (${engagementSpikeRatio}× baseline)`,
      threshold: '≥ 2.2× baseline',
      explanation: `Recent engagement rate jumped to ${engagementSpikeRatio}× the creator's historical baseline (${baseline.toFixed(1)}%).`,
    });
  } else if (engagementSpikeRatio >= 1.6) {
    totalPoints += 14;
    triggeredRules.push({
      id: 'engagement-spike-med',
      label: 'Notable engagement lift vs. baseline',
      points: 14,
      measured: `${creator.engagementRate.toFixed(1)}% (${engagementSpikeRatio}× baseline)`,
      threshold: '1.6×–2.19× baseline',
      explanation: `Engagement rate is ${engagementSpikeRatio}× above historical baseline; may reflect viral content or promotional boosts.`,
    });
  }

  // Rule 3: Unusual 7-day follower growth surge
  if (creator.followerGrowthPct7d >= 35) {
    totalPoints += 20;
    triggeredRules.push({
      id: 'follower-surge-high',
      label: 'Unusual 7-day follower growth surge',
      points: 20,
      measured: `+${creator.followerGrowthPct7d}% in 7d`,
      threshold: '≥ +35%',
      explanation:
        'Follower count grew rapidly over 7 days without a matching verified campaign milestone.',
    });
  } else if (creator.followerGrowthPct7d >= 20) {
    totalPoints += 10;
    triggeredRules.push({
      id: 'follower-surge-med',
      label: 'Elevated 7-day follower growth',
      points: 10,
      measured: `+${creator.followerGrowthPct7d}% in 7d`,
      threshold: '+20%–34%',
      explanation:
        'Above-average short-term follower velocity detected; verify organic referral source.',
    });
  }

  // Rule 4: Inconsistent audience metrics
  if (creator.audienceConsistencyScore < 60) {
    totalPoints += 15;
    triggeredRules.push({
      id: 'audience-inconsistency-high',
      label: 'Inconsistent audience demographic & geo metrics',
      points: 15,
      measured: `${creator.audienceConsistencyScore}/100 consistency`,
      threshold: '< 60/100',
      explanation:
        'Audience geography and age-bracket distribution diverge significantly from declared niche benchmarks.',
    });
  } else if (creator.audienceConsistencyScore < 75) {
    totalPoints += 7;
    triggeredRules.push({
      id: 'audience-inconsistency-med',
      label: 'Moderate audience metric variance',
      points: 7,
      measured: `${creator.audienceConsistencyScore}/100 consistency`,
      threshold: '60–74/100',
      explanation:
        'Minor mismatch between declared creator niche and sampled audience region mix.',
    });
  }

  // Rule 5: Suspicious engagement pattern (comment-to-like ratio outlier)
  if (creator.commentLikeRatio < 0.012 || creator.commentLikeRatio > 0.18) {
    totalPoints += 10;
    triggeredRules.push({
      id: 'engagement-pattern-outlier',
      label: 'Atypical comment-to-like engagement pattern',
      points: 10,
      measured: `${(creator.commentLikeRatio * 100).toFixed(2)}% ratio`,
      threshold: 'Normal: 1.2%–18.0%',
      explanation:
        creator.commentLikeRatio < 0.012
          ? 'Very high like volume accompanied by unusually low comment participation.'
          : 'Unusually repetitive comment bursts relative to total post likes.',
    });
  }

  const riskScore = Math.min(100, Math.max(0, totalPoints));
  const riskLevel = classifyRiskLevel(riskScore);

  const sortedRules = [...triggeredRules].sort((a, b) => b.points - a.points);
  const detectionReason =
    sortedRules.length > 0
      ? sortedRules[0].label
      : 'Metrics within expected organic range';

  return {
    ...creator,
    engagementSpikeRatio,
    riskScore,
    riskLevel,
    detectionReason,
    triggeredRules: sortedRules,
    verificationStatus:
      riskLevel === 'Low'
        ? 'Simulated Baseline — No Anomaly Flagged'
        : 'Simulated Anomaly Flag — Pending Human Review (Not Verified Fraud)',
  };
}

export function evaluateAllCreators(creators) {
  return creators.map(evaluateCreatorRisk);
}

export function computeRiskSummary(evaluatedCreators) {
  const total = evaluatedCreators.length;
  const highRiskCount = evaluatedCreators.filter(
    (c) => c.riskLevel === 'High'
  ).length;
  const mediumRiskCount = evaluatedCreators.filter(
    (c) => c.riskLevel === 'Medium'
  ).length;
  const avgRiskScore =
    total > 0
      ? Number(
          (
            evaluatedCreators.reduce((sum, c) => sum + c.riskScore, 0) / total
          ).toFixed(1)
        )
      : 0;
  const flaggedCampaigns = evaluatedCreators.reduce(
    (sum, c) => sum + (c.flaggedCampaigns || 0),
    0
  );

  return {
    totalCreatorsAnalyzed: total,
    highRiskCount,
    mediumRiskCount,
    avgRiskScore,
    flaggedCampaigns,
  };
}

export function computeRiskDistribution(evaluatedCreators) {
  const counts = { Low: 0, Medium: 0, High: 0 };
  evaluatedCreators.forEach((c) => {
    counts[c.riskLevel] = (counts[c.riskLevel] || 0) + 1;
  });

  return [
    { label: 'Low Risk (0–39)', level: 'Low', count: counts.Low, color: '#059669' },
    {
      label: 'Medium Risk (40–69)',
      level: 'Medium',
      count: counts.Medium,
      color: '#d97706',
    },
    { label: 'High Risk (70–100)', level: 'High', count: counts.High, color: '#dc2626' },
  ];
}

export function computeRiskByNiche(evaluatedCreators) {
  const byNiche = {};
  evaluatedCreators.forEach((c) => {
    if (!byNiche[c.niche]) {
      byNiche[c.niche] = { niche: c.niche, totalScore: 0, count: 0, highRisk: 0 };
    }
    byNiche[c.niche].totalScore += c.riskScore;
    byNiche[c.niche].count += 1;
    if (c.riskLevel === 'High') {
      byNiche[c.niche].highRisk += 1;
    }
  });

  return Object.values(byNiche)
    .map((entry) => ({
      label: entry.niche,
      avgScore: Math.round(entry.totalScore / entry.count),
      count: entry.count,
      highRisk: entry.highRisk,
    }))
    .sort((a, b) => b.avgScore - a.avgScore);
}

export function computeEngagementAnomalies(evaluatedCreators) {
  return [...evaluatedCreators]
    .sort((a, b) => b.engagementSpikeRatio - a.engagementSpikeRatio)
    .slice(0, 6)
    .map((c) => ({
      creatorId: c.creatorId,
      creatorName: c.creatorName,
      niche: c.niche,
      baseline: c.baselineEngagementRate,
      observed: c.engagementRate,
      spikeRatio: c.engagementSpikeRatio,
      riskLevel: c.riskLevel,
    }));
}
