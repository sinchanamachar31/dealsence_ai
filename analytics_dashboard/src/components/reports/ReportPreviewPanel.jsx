import { REPORT_CATEGORIES } from '../../data/mockReportsData';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import LineTrendChart from '../charts/LineTrendChart';
import MultiSeriesLineChart from '../charts/MultiSeriesLineChart';
import './ReportPreviewPanel.css';

export default function ReportPreviewPanel({
  snapshot,
  selectedCategory,
  onSelectCategory,
}) {
  const previewHeaders = snapshot.csvHeaders.slice(1, 6);
  const previewRows = snapshot.csvRows
    .slice(0, 5)
    .map((row) => row.slice(1, 6));

  return (
    <ChartCard
      title="Report Preview"
      subtitle="Select a report category to inspect KPIs, trend charts, insights, and exportable rows"
      action={
        <span className="report-preview__badge">
          {snapshot.csvRows.length} records ready
        </span>
      }
    >
      <div className="report-preview">
        <div
          className="report-preview__tabs"
          role="tablist"
          aria-label="Report categories"
        >
          {REPORT_CATEGORIES.map((category) => {
            const isActive = category.id === selectedCategory;
            return (
              <button
                key={category.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`report-preview__tab ${
                  isActive ? 'report-preview__tab--active' : ''
                }`}
                onClick={() => onSelectCategory(category.id)}
              >
                <Icon name={category.icon} size={15} />
                <span>{category.shortName}</span>
              </button>
            );
          })}
        </div>

        <div className="report-preview__banner">
          <div>
            <h4 className="report-preview__title">{snapshot.category.title}</h4>
            <p className="report-preview__desc">
              {snapshot.category.description}
            </p>
          </div>
          <span className="report-preview__range-pill">
            Window: {snapshot.dateRange.label}
          </span>
        </div>

        <div className="report-preview__kpis">
          {snapshot.kpis.map((kpi) => {
            const isUp = kpi.growth >= 0;
            return (
              <div key={kpi.id} className="report-preview__kpi">
                <span className="report-preview__kpi-label">{kpi.label}</span>
                <div className="report-preview__kpi-row">
                  <span className="report-preview__kpi-val">{kpi.value}</span>
                  <span
                    className={`report-preview__kpi-trend ${
                      isUp
                        ? 'report-preview__kpi-trend--up'
                        : 'report-preview__kpi-trend--down'
                    }`}
                  >
                    {isUp ? '+' : ''}
                    {kpi.growth.toFixed(1)}%
                  </span>
                </div>
              </div>
            );
          })}
        </div>

        <div className="report-preview__visuals">
          <div className="report-preview__chart-box">
            <h5 className="report-preview__subhead">{snapshot.chartTitle}</h5>
            {snapshot.chartType === 'multiLine' ? (
              <MultiSeriesLineChart data={snapshot.chartData} />
            ) : (
              <LineTrendChart
                data={snapshot.chartData}
                seriesLabel={snapshot.chartSeriesLabel}
                unitLabel={snapshot.chartUnitLabel}
              />
            )}
          </div>

          <div className="report-preview__insights-box">
            <h5 className="report-preview__subhead">Key Insights</h5>
            <ul className="report-preview__insights">
              {snapshot.insights.map((text, idx) => (
                <li key={idx} className="report-preview__insight-item">
                  <span className="report-preview__bullet" aria-hidden="true" />
                  <span>{text}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="report-preview__sample">
          <div className="report-preview__sample-header">
            <h5 className="report-preview__subhead">
              Export Dataset Preview (First 5 Rows)
            </h5>
            <span className="report-preview__sample-note">
              Full {snapshot.csvRows.length}-row dataset included in CSV export
            </span>
          </div>

          <div className="report-preview__table-wrap">
            <table className="report-preview__table">
              <thead>
                <tr>
                  {previewHeaders.map((header) => (
                    <th key={header} scope="col">
                      {header}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {previewRows.map((row, rIdx) => (
                  <tr key={rIdx}>
                    {row.map((cell, cIdx) => (
                      <td key={cIdx}>{cell}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </ChartCard>
  );
}
