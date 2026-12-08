import html2canvas from 'html2canvas';
import jsPDF from 'jspdf';

const MARGIN = 16; // mm
const PAGE_W = 297; // A4 landscape width mm
const PAGE_H = 210; // A4 landscape height mm

async function domToCanvas(element) {
  return html2canvas(element, {
    scale: 2,
    useCORS: true,
    backgroundColor: '#ffffff',
    logging: false,
  });
}

function getRowBreakpoints(element, canvas) {
  if (!element) return [];
  const rows = element.querySelectorAll('tr');
  if (!rows.length) return [];
  const elementRect = element.getBoundingClientRect();
  const scale = canvas.height / elementRect.height;
  const breakpoints = [];
  rows.forEach((row) => {
    const rect = row.getBoundingClientRect();
    const bottomPx = (rect.bottom - elementRect.top) * scale;
    breakpoints.push(bottomPx);
  });
  return breakpoints;
}

function addImageSliced(pdf, canvas, xMm, yStartMm, maxWidthMm, maxHeightMm, sourceElement) {
  const canvasPxPerMm = canvas.width / maxWidthMm;
  const maxHeightPx = maxHeightMm * canvasPxPerMm;
  const totalHeightPx = canvas.height;
  const imgW = maxWidthMm;
  const breakpoints = getRowBreakpoints(sourceElement, canvas);

  let sliceTop = 0;
  let firstSlice = true;

  while (sliceTop < totalHeightPx) {
    if (!firstSlice) {
      pdf.addPage('a4', 'landscape');
      yStartMm = MARGIN;
    }

    const remaining = totalHeightPx - sliceTop;
    let sliceHeightPx = Math.min(maxHeightPx, remaining);

    if (sliceHeightPx < remaining && breakpoints.length) {
      const maxBottom = sliceTop + sliceHeightPx;
      let bestBoundary = 0;
      for (const bp of breakpoints) {
        if (bp > sliceTop && bp <= maxBottom) bestBoundary = bp;
        else if (bp > maxBottom) break;
      }
      const candidate = bestBoundary - sliceTop;
      if (candidate > maxHeightPx * 0.3) {
        sliceHeightPx = candidate;
      }
    }

    sliceHeightPx = Math.round(sliceHeightPx);
    const sliceHeightMm = sliceHeightPx / canvasPxPerMm;

    const tmp = document.createElement('canvas');
    tmp.width = canvas.width;
    tmp.height = sliceHeightPx;
    tmp.getContext('2d').drawImage(canvas, 0, sliceTop, canvas.width, sliceHeightPx, 0, 0, canvas.width, sliceHeightPx);

    const sliceDataUrl = tmp.toDataURL('image/png');
    pdf.addImage(sliceDataUrl, 'PNG', xMm, yStartMm, imgW, sliceHeightMm);

    sliceTop += sliceHeightPx;
    firstSlice = false;
  }
}

export async function exportEvaluationPdf({ chartsRef, tableRef }) {
  const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' });

  const usableW = PAGE_W - MARGIN * 2;
  const now = new Date();
  const timestamp = now.toLocaleString('de-CH', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });

  // ── Page 1: title + charts ──────────────────────────────────────────────
  pdf.setFontSize(16);
  pdf.setFont('helvetica', 'bold');
  pdf.text('Evaluation Report', MARGIN, MARGIN + 6);

  pdf.setFontSize(9);
  pdf.setFont('helvetica', 'normal');
  pdf.setTextColor(120);
  pdf.text(`Generated: ${timestamp}`, MARGIN, MARGIN + 12);
  pdf.setTextColor(0);

  let yOffset = MARGIN + 18;

  if (chartsRef) {
    const chartsCanvas = await domToCanvas(chartsRef);
    const chartsAspect = chartsCanvas.height / chartsCanvas.width;
    const chartsH = usableW * chartsAspect;
    const availableH = PAGE_H - yOffset - MARGIN;

    if (chartsH <= availableH) {
      pdf.addImage(chartsCanvas.toDataURL('image/png'), 'PNG', MARGIN, yOffset, usableW, chartsH);
    } else {
      const scaledH = availableH;
      const scaledW = scaledH / chartsAspect;
      const xCenter = MARGIN + (usableW - scaledW) / 2;
      pdf.addImage(chartsCanvas.toDataURL('image/png'), 'PNG', xCenter, yOffset, scaledW, scaledH);
    }
  }

  // ── Page 2+: table ──────────────────────────────────────────────────────
  if (tableRef) {
    pdf.addPage('a4', 'landscape');
    const tableCanvas = await domToCanvas(tableRef);
    const availableH = PAGE_H - MARGIN * 2;
    addImageSliced(pdf, tableCanvas, MARGIN, MARGIN, usableW, availableH, tableRef);
  }

  pdf.save(`evaluation-report-${now.toISOString().slice(0, 10)}.pdf`);
}
