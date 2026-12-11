import ChartCard from '../ui/ChartCard';
import './SellerActivityPanels.css';

export default function SellerActivityPanels({
  recentRegistrations,
  mostActiveSellers,
  topCampaignSellers,
}) {
  return (
    <section
      className="seller-activity"
      aria-label="Seller activity highlights"
    >
      <ChartCard
        title="Recent Seller Registrations"
        subtitle="Latest storefront accounts onboarded"
      >
        <ul className="seller-activity__list">
          {recentRegistrations.map((item) => (
            <li key={item.id} className="seller-activity__row">
              <div className="seller-activity__primary">
                <span className="seller-activity__title">
                  {item.businessName}
                </span>
                <span className="seller-activity__sub">
                  {item.sellerName} &middot; {item.location}
                </span>
              </div>

              <div className="seller-activity__right">
                <span
                  className={`seller-badge seller-badge--${item.status.toLowerCase()}`}
                >
                  {item.status}
                </span>
                <span className="seller-activity__time">
                  {item.registeredAt}
                </span>
              </div>
            </li>
          ))}
        </ul>
      </ChartCard>

      <ChartCard
        title="Most Active Sellers"
        subtitle="Highest creator engagement & response speed"
      >
        <ul className="seller-activity__list">
          {mostActiveSellers.map((item, idx) => (
            <li key={item.id} className="seller-activity__row">
              <div className="seller-activity__ranked">
                <span className="seller-activity__rank">{idx + 1}</span>
                <div className="seller-activity__primary">
                  <span className="seller-activity__title">
                    {item.businessName}
                  </span>
                  <span className="seller-activity__sub">
                    {item.sellerName} &middot; {item.secondary}
                  </span>
                </div>
              </div>

              <span className="seller-activity__pill">{item.metricLabel}</span>
            </li>
          ))}
        </ul>
      </ChartCard>

      <ChartCard
        title="Top Campaign Creators"
        subtitle="Sellers launching the most campaigns"
      >
        <ul className="seller-activity__list">
          {topCampaignSellers.map((item, idx) => (
            <li key={item.id} className="seller-activity__row">
              <div className="seller-activity__ranked">
                <span className="seller-activity__rank seller-activity__rank--navy">
                  {idx + 1}
                </span>
                <div className="seller-activity__primary">
                  <span className="seller-activity__title">
                    {item.businessName}
                  </span>
                  <span className="seller-activity__sub">
                    {item.sellerName}
                  </span>
                </div>
              </div>

              <div className="seller-activity__right">
                <span className="seller-activity__metric-strong">
                  {item.campaigns} campaigns
                </span>
                <span className="seller-activity__time">
                  {item.budget} total
                </span>
              </div>
            </li>
          ))}
        </ul>
      </ChartCard>
    </section>
  );
}
