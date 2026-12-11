import './ServiceHealthCards.css';

const STATUS_CLASS_MAP = {
  Operational: 'operational',
  'Elevated Latency': 'elevated',
  Degraded: 'degraded',
};

export default function ServiceHealthCards({ services }) {
  return (
    <section
      className="service-cards"
      aria-label="Simulated service monitoring status"
    >
      <div className="service-cards__header">
        <div>
          <h3 className="service-cards__title">Service Monitoring</h3>
          <p className="service-cards__subtitle">
            Simulated health checks across core DealSense platform services
          </p>
        </div>
        <span className="service-cards__demo-tag">Simulated Telemetry</span>
      </div>

      <div className="service-cards__grid">
        {services.map((service) => {
          const statusTone = STATUS_CLASS_MAP[service.status] || 'operational';
          return (
            <article key={service.id} className="service-card">
              <div className="service-card__top">
                <div>
                  <h4 className="service-card__name">{service.name}</h4>
                  <p className="service-card__role">{service.role}</p>
                </div>
                <span
                  className={`service-card__status service-card__status--${statusTone}`}
                >
                  <span className="service-card__dot" aria-hidden="true" />
                  <span>{service.status}</span>
                </span>
              </div>

              <dl className="service-card__metrics">
                <div className="service-card__metric">
                  <dt>Uptime</dt>
                  <dd>{service.uptime}</dd>
                </div>
                <div className="service-card__metric">
                  <dt>Avg Latency</dt>
                  <dd>{service.avgLatency}</dd>
                </div>
                <div className="service-card__metric">
                  <dt>Error Rate</dt>
                  <dd>{service.errorRate}</dd>
                </div>
              </dl>

              <p className="service-card__checked">{service.lastChecked}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}
