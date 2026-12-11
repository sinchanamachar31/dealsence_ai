import './ServiceBreakdownCard.css';

export default function ServiceBreakdownCard({ items }) {
  if (!items || items.length === 0) {
    return null;
  }

  return (
    <ul className="svc-breakdown">
      {items.map((item) => {
        const barWidth = Math.max(20, Math.min(100, item.uptime));
        const isElevated = item.latencyMs > 200;

        return (
          <li key={item.name} className="svc-breakdown__item">
            <div className="svc-breakdown__row">
              <span className="svc-breakdown__name">{item.name}</span>
              <div className="svc-breakdown__stats">
                <span
                  className={`svc-breakdown__latency ${
                    isElevated ? 'svc-breakdown__latency--warn' : ''
                  }`}
                >
                  {item.latencyMs} ms
                </span>
                <span className="svc-breakdown__err">{item.errorRate} err</span>
                <span className="svc-breakdown__uptime">
                  {item.uptime.toFixed(2)}%
                </span>
              </div>
            </div>

            <div
              className="svc-breakdown__track"
              role="progressbar"
              aria-valuenow={item.uptime}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label={`${item.name}: ${item.uptime}% simulated uptime`}
            >
              <div
                className={`svc-breakdown__fill ${
                  isElevated ? 'svc-breakdown__fill--warn' : ''
                }`}
                style={{ width: `${barWidth}%` }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
