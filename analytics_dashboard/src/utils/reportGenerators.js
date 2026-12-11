function escapeCsvCell(value) {
  const str = String(value ?? '');
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function buildCsvContent(snapshot) {
  const headerLine = snapshot.csvHeaders.map(escapeCsvCell).join(',');
  const dataLines = snapshot.csvRows.map((row) =>
    row.map(escapeCsvCell).join(',')
  );
  return [headerLine, ...dataLines].join('\r\n');
}

export function buildReportFilename(snapshot, extension, customDate) {
  const dateStamp = customDate || new Date().toISOString().slice(0, 10);
  return `${snapshot.category.filePrefix}-${snapshot.dateRange.id}-${dateStamp}.${extension}`;
}

export function downloadCsvReport(snapshot, filename) {
  const csvContent = buildCsvContent(snapshot);
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);

  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);

  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function createPdfDocument(snapshot, generatedDateLabel) {
  const { jsPDF } = await import('jspdf');
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 42;
  const contentWidth = pageWidth - margin * 2;
  const timestamp =
    generatedDateLabel || new Date().toISOString().slice(0, 10);

  // Header Banner
  doc.setFillColor(11, 22, 44);
  doc.rect(0, 0, pageWidth, 92, 'F');

  doc.setTextColor(147, 197, 253);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(9.5);
  doc.text('DEALSENSE ANALYTICS · EXECUTIVE REPORT', margin, 30);

  doc.setTextColor(255, 255, 255);
  doc.setFontSize(18);
  doc.text(snapshot.category.title, margin, 54);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  doc.setTextColor(203, 213, 225);
  doc.text(
    `Date Range: ${snapshot.dateRange.label}   |   Generated: ${timestamp}`,
    margin,
    74
  );

  let cursorY = 118;

  // KPI Summary Section
  doc.setTextColor(15, 23, 42);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('KPI Summary', margin, cursorY);
  cursorY += 14;

  const cols = 2;
  const gap = 12;
  const boxWidth = (contentWidth - gap) / cols;
  const boxHeight = 52;

  snapshot.kpis.forEach((kpi, index) => {
    const col = index % cols;
    const row = Math.floor(index / cols);
    const x = margin + col * (boxWidth + gap);
    const y = cursorY + row * (boxHeight + 10);

    doc.setFillColor(248, 250, 252);
    doc.setDrawColor(226, 232, 240);
    doc.roundedRect(x, y, boxWidth, boxHeight, 5, 5, 'FD');

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8.5);
    doc.setTextColor(71, 85, 105);
    doc.text(kpi.label, x + 12, y + 18);

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(14);
    doc.setTextColor(15, 23, 42);
    doc.text(String(kpi.value), x + 12, y + 38);

    const growthText = `${kpi.growth >= 0 ? '+' : ''}${kpi.growth.toFixed(1)}%`;
    if (kpi.growth >= 0) {
      doc.setTextColor(5, 150, 105);
    } else {
      doc.setTextColor(220, 38, 38);
    }
    doc.setFontSize(9);
    doc.text(growthText, x + boxWidth - 12, y + 38, { align: 'right' });
  });

  const kpiRows = Math.ceil(snapshot.kpis.length / cols);
  cursorY += kpiRows * (boxHeight + 10) + 18;

  // Key Insights Section
  doc.setTextColor(15, 23, 42);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('Key Insights', margin, cursorY);
  cursorY += 16;

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);
  doc.setTextColor(51, 65, 85);

  snapshot.insights.forEach((insight) => {
    const lines = doc.splitTextToSize(`•  ${insight}`, contentWidth);
    doc.text(lines, margin, cursorY);
    cursorY += lines.length * 13 + 4;
  });

  cursorY += 12;

  // Records Preview Table
  if (cursorY > pageHeight - 150) {
    doc.addPage();
    cursorY = margin;
  }

  doc.setTextColor(15, 23, 42);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('Sample Data Summary (Top Records)', margin, cursorY);
  cursorY += 14;

  const previewHeaders = snapshot.csvHeaders.slice(1, 6);
  const previewRows = snapshot.csvRows.slice(0, 8).map((row) => row.slice(1, 6));
  const colWidth = contentWidth / previewHeaders.length;

  // Table header
  doc.setFillColor(241, 245, 249);
  doc.rect(margin, cursorY, contentWidth, 22, 'F');
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8);
  doc.setTextColor(30, 41, 59);
  previewHeaders.forEach((header, idx) => {
    const cellText = doc.splitTextToSize(String(header), colWidth - 8)[0];
    doc.text(cellText, margin + idx * colWidth + 6, cursorY + 14);
  });
  cursorY += 22;

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8);
  doc.setTextColor(51, 65, 85);

  previewRows.forEach((row, rowIdx) => {
    if (cursorY > pageHeight - 54) {
      doc.addPage();
      cursorY = margin;
    }
    if (rowIdx % 2 === 1) {
      doc.setFillColor(248, 250, 252);
      doc.rect(margin, cursorY, contentWidth, 20, 'F');
    }
    row.forEach((cell, colIdx) => {
      const text = String(cell ?? '');
      const truncated = text.length > 22 ? `${text.slice(0, 20)}..` : text;
      doc.text(truncated, margin + colIdx * colWidth + 6, cursorY + 13);
    });
    cursorY += 20;
  });

  // Footer
  doc.setFontSize(8);
  doc.setTextColor(100, 116, 139);
  doc.text(
    'DealSense Analytics · Standalone Simulated Reporting Export',
    margin,
    pageHeight - 24
  );

  return doc;
}

export async function downloadPdfReport(
  snapshot,
  filename,
  generatedDateLabel
) {
  const doc = await createPdfDocument(snapshot, generatedDateLabel);
  doc.save(filename);
}
