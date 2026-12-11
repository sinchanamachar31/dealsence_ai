import ChartCard from '../ui/ChartCard';
import BreakdownBarList from '../charts/BreakdownBarList';
import './NicheMatchingPanels.css';

export default function NicheMatchingPanels({
  mostMatchedNiches,
  demandVsSupply,
  selectedNiche,
  onSelectNiche,
}) {
  const underservedNiches = demandVsSupply.filter((item) => item.isUnderserved);

  return (
    <section className="niche-panels" aria-label="Niche matching analytics">
      <ChartCard
        title="Most Frequently Matched Niches"
        subtitle="Click a niche to filter matching records below"
        action={
          selectedNiche !== 'All' ? (
            <button
              type="button"
              className="niche-panels__clear-chip"
              onClick={() => onSelectNiche('All')}
            >
              {selectedNiche} &times;
            </button>
          ) : null
        }
      >
        <BreakdownBarList
          items={mostMatchedNiches}
          tone="blue"
          onSelect={onSelectNiche}
          activeLabel={selectedNiche !== 'All' ? selectedNiche : null}
        />
      </ChartCard>

      <ChartCard
        title="Seller Demand vs. Creator Supply by Niche"
        subtitle="Normalized demand & availability index (0–100)"
        action={
          <div className="demand-legend">
            <span className="demand-legend__item">
              <span className="demand-legend__dot demand-legend__dot--demand" />
              Demand
            </span>
            <span className="demand-legend__item">
              <span className="demand-legend__dot demand-legend__dot--supply" />
              Supply
            </span>
          </div>
        }
      >
        {underservedNiches.length > 0 && (
          <div className="supply-alert" role="note">
            <strong>Supply Gap Alert:</strong>{' '}
            {underservedNiches.map((n) => n.niche).join(' & ')} show high seller
            demand with constrained creator availability.
          </div>
        )}

        <ul className="demand-list">
          {demandVsSupply.map((item) => (
            <li key={item.niche} className="demand-list__item">
              <div className="demand-list__header">
                <span className="demand-list__niche">{item.niche}</span>
                <span
                  className={`demand-list__badge ${
                    item.isUnderserved
                      ? 'demand-list__badge--gap'
                      : 'demand-list__badge--ok'
                  }`}
                >
                  {item.gapStatus}
                </span>
              </div>

              <div className="demand-list__bars">
                <div className="demand-list__bar-row">
                  <span className="demand-list__bar-label">Demand</span>
                  <div className="demand-list__track">
                    <div
                      className="demand-list__fill demand-list__fill--demand"
                      style={{ width: `${item.sellerDemand}%` }}
                    />
                  </div>
                  <span className="demand-list__val">{item.sellerDemand}</span>
                </div>

                <div className="demand-list__bar-row">
                  <span className="demand-list__bar-label">Supply</span>
                  <div className="demand-list__track">
                    <div
                      className="demand-list__fill demand-list__fill--supply"
                      style={{ width: `${item.creatorSupply}%` }}
                    />
                  </div>
                  <span className="demand-list__val">{item.creatorSupply}</span>
                </div>
              </div>
            </li>
          ))}
        </ul>
      </ChartCard>
    </section>
  );
}
