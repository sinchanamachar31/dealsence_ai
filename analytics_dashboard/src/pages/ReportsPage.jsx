import { useEffect, useMemo, useState } from 'react';
import {
  getReportSnapshot,
  INITIAL_REPORT_HISTORY,
  REPORT_CATEGORIES,
  REPORT_FORMATS,
} from '../data/mockReportsData';
import {
  buildReportFilename,
  downloadCsvReport,
  downloadPdfReport,
} from '../utils/reportGenerators';
import {
  loadReportHistory,
  saveReportHistory,
} from '../utils/settingsStorage';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import Icon from '../components/ui/Icon';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import ReportPreviewPanel from '../components/reports/ReportPreviewPanel';
import ReportHistoryTable from '../components/reports/ReportHistoryTable';
import './ReportsPage.css';

export default function ReportsPage({ defaultDateRange = '30d' }) {
  const [selectedCategory, setSelectedCategory] = useState('platform-overview');
  const [dateRange, setDateRange] = useState(defaultDateRange);
  const [selectedFormat, setSelectedFormat] = useState('PDF');
  const [history, setHistory] = useState(() =>
    loadReportHistory(INITIAL_REPORT_HISTORY)
  );
  const [exportMessage, setExportMessage] = useState('');

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  useEffect(() => {
    saveReportHistory(history);
  }, [history]);

  const snapshot = useMemo(
    () => getReportSnapshot(selectedCategory, dateRange),
    [selectedCategory, dateRange]
  );

  const generatedThisMonth = useMemo(() => {
    const currentMonthPrefix = new Date().toISOString().slice(0, 7);
    const decemberOrCurrentCount = history.filter(
      (item) =>
        item.generatedDate.startsWith('2026-12') ||
        item.generatedDate.startsWith(currentMonthPrefix)
    ).length;
    return 19 + decemberOrCurrentCount;
  }, [history]);

  const totalReportsGenerated = 135 + history.length;

  const triggerExport = async (
    categoryId,
    rangeId,
    format,
    addToHistory = true
  ) => {
    const targetSnapshot = getReportSnapshot(categoryId, rangeId);
    const todayIso = new Date().toISOString().slice(0, 10);
    const extension = format.toLowerCase();
    const filename = buildReportFilename(targetSnapshot, extension, todayIso);

    if (format === 'CSV') {
      downloadCsvReport(targetSnapshot, filename);
    } else {
      await downloadPdfReport(targetSnapshot, filename, todayIso);
    }

    if (addToHistory) {
      const newEntry = {
        id: `rep-${Date.now()}`,
        reportName: `${targetSnapshot.category.title} — ${targetSnapshot.dateRange.shortLabel}`,
        categoryId: targetSnapshot.category.id,
        categoryLabel: targetSnapshot.category.title,
        dateRangeId: targetSnapshot.dateRange.id,
        generatedDate: todayIso,
        format,
        status: 'Completed',
      };
      setHistory((prev) => [newEntry, ...prev]);
    }

    setExportMessage(`Downloaded ${filename} (${format})`);
  };

  const handleHistoryDownload = (item) => {
    triggerExport(item.categoryId, item.dateRangeId || '30d', item.format, false);
  };

  return (
    <div className="reports-page">
      <div className="reports-page__header">
        <div className="reports-page__intro">
          <h2 className="reports-page__heading">Analytics Reports</h2>
          <p className="reports-page__subheading">
            Preview simulated platform datasets, generate downloadable CSV or
            PDF reports locally, and manage past exports.
          </p>
        </div>
      </div>

      <section
        className="reports-page__kpis"
        aria-label="Report overview metrics"
      >
        <StatCard
          label="Total Reports Generated"
          value={totalReportsGenerated.toLocaleString()}
          growth={16.4}
          icon="fileText"
          subtitle="All-time local & scheduled exports"
          comparisonText="vs prior quarter"
          accent="navy"
        />
        <StatCard
          label="Reports Generated This Month"
          value={generatedThisMonth.toLocaleString()}
          growth={21.2}
          icon="activity"
          subtitle="CSV & PDF executive summaries"
          comparisonText="vs last month"
          accent="blue"
        />
        <StatCard
          label="Available Report Categories"
          value={String(REPORT_CATEGORIES.length)}
          growth={0.0}
          icon="layers"
          subtitle="Overview, Seller, Creator, Campaign, Matching"
          comparisonText="All datasets synced"
          accent="teal"
        />
      </section>

      <ChartCard
        title="Report Builder & Export Filters"
        subtitle="Configure date range, report category, and output format before generating a local download"
      >
        <div className="reports-filters">
          <div className="reports-filters__group">
            <span className="reports-filters__label">Date Range</span>
            <DateRangeFilter value={dateRange} onChange={setDateRange} />
          </div>

          <label className="reports-filters__group">
            <span className="reports-filters__label">Report Category</span>
            <select
              className="reports-filters__select"
              value={selectedCategory}
              onChange={(event) => setSelectedCategory(event.target.value)}
              aria-label="Select report category"
            >
              {REPORT_CATEGORIES.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.title}
                </option>
              ))}
            </select>
          </label>

          <div className="reports-filters__group">
            <span className="reports-filters__label">Report Format</span>
            <div
              className="reports-filters__format-toggle"
              role="group"
              aria-label="Select report format"
            >
              {REPORT_FORMATS.map((format) => {
                const isActive = format === selectedFormat;
                return (
                  <button
                    key={format}
                    type="button"
                    className={`reports-filters__format-btn ${
                      isActive ? 'reports-filters__format-btn--active' : ''
                    }`}
                    onClick={() => setSelectedFormat(format)}
                    aria-pressed={isActive}
                  >
                    {format}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="reports-filters__actions">
            <button
              type="button"
              className="reports-filters__export-btn"
              onClick={() =>
                triggerExport(selectedCategory, dateRange, selectedFormat, true)
              }
            >
              <Icon name="download" size={16} />
              <span>Export {selectedFormat}</span>
            </button>

            <button
              type="button"
              className="reports-filters__secondary-btn"
              onClick={() =>
                triggerExport(
                  selectedCategory,
                  dateRange,
                  selectedFormat === 'PDF' ? 'CSV' : 'PDF',
                  true
                )
              }
            >
              Export {selectedFormat === 'PDF' ? 'CSV' : 'PDF'}
            </button>
          </div>
        </div>

        {exportMessage && (
          <div className="reports-filters__status" role="status">
            <span>{exportMessage}</span>
            <button
              type="button"
              className="reports-filters__status-close"
              onClick={() => setExportMessage('')}
              aria-label="Dismiss export notification"
            >
              &times;
            </button>
          </div>
        )}
      </ChartCard>

      <ReportPreviewPanel
        snapshot={snapshot}
        selectedCategory={selectedCategory}
        onSelectCategory={setSelectedCategory}
      />

      <ReportHistoryTable
        history={history}
        onDownloadReport={handleHistoryDownload}
      />
    </div>
  );
}
