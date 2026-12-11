import ChartCard from '../ui/ChartCard';
import './AlertDetailPanel.css';

export default function AlertDetailPanel({
  alert,
  onToggleStatus,
  onToggleRead,
}) {
  if (!alert) {
    return null;
  }

  return (
    <ChartCard
      title={`Alert Details: ${alert.title}`}
      subtitle={`${alert.id} · ${alert.category} · Created ${alert.createdAt}`}
      action={
        <div className="alert-detail__header-badges">
          <span
            className={`alert-sev-badge alert-sev-badge--${alert.severity.toLowerCase()}`}
          >
            {alert.severity}
          </span>
          <span
            className={`alert-status-badge alert-status-badge--${alert.status.toLowerCase()}`}
          >
            {alert.status}
          </span>
          <span className="alert-detail__sim-tag">Simulated Alert</span>
        </div>
      }
    >
      <div className="alert-detail">
        <div className="alert-detail__notice" role="note">
          <strong>Simulated Alert Notice:</strong> This entry is generated from
          local mock telemetry and is not an actual platform incident or live
          DealSense AI alert.
        </div>

        <div className="alert-detail__grid">
          <div className="alert-detail__block">
            <h4 className="alert-detail__label">Description</h4>
            <p className="alert-detail__text">{alert.description}</p>
          </div>

          <div className="alert-detail__block">
            <h4 className="alert-detail__label">Trigger Reason</h4>
            <p className="alert-detail__text">{alert.reason}</p>
          </div>

          <div className="alert-detail__block">
            <h4 className="alert-detail__label">Affected Entity</h4>
            <p className="alert-detail__entity">{alert.relatedEntity}</p>
          </div>

          <div className="alert-detail__block alert-detail__block--action">
            <h4 className="alert-detail__label">Suggested Admin Action</h4>
            <p className="alert-detail__text">{alert.suggestedAction}</p>
          </div>
        </div>

        <div className="alert-detail__footer">
          <span className="alert-detail__read-state">
            Read Status: <strong>{alert.isRead ? 'Read' : 'Unread'}</strong>
          </span>

          <div className="alert-detail__buttons">
            <button
              type="button"
              className="alert-detail__btn alert-detail__btn--secondary"
              onClick={() => onToggleRead(alert.id)}
            >
              {alert.isRead ? 'Mark as Unread' : 'Mark as Read'}
            </button>

            <button
              type="button"
              className={`alert-detail__btn ${
                alert.status === 'Resolved'
                  ? 'alert-detail__btn--reopen'
                  : 'alert-detail__btn--resolve'
              }`}
              onClick={() => onToggleStatus(alert.id)}
            >
              {alert.status === 'Resolved'
                ? 'Reopen Alert'
                : 'Mark as Resolved'}
            </button>
          </div>
        </div>
      </div>
    </ChartCard>
  );
}
