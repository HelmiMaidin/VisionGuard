"use strict";

// Reports contain only SQL aggregates; JavaScript draws bars and opens evidence.
(() => {
  const page = document.querySelector('#reports-page');
  if (!page) return;
  const form = document.querySelector('#report-filter-form');
  document.querySelector('#report-period')?.addEventListener('change', () => form.requestSubmit());

  page.querySelectorAll('[data-report-bars]').forEach(chart => {
    const rows = [...chart.querySelectorAll('[data-count]')];
    const maximum = Math.max(1, ...rows.map(row => Number(row.dataset.count) || 0));
    for (const row of rows) {
      const value = Math.max(0, Number(row.dataset.count) || 0);
      row.querySelector('.report-bar-fill').style.width = Math.min(100, value / maximum * 100) + '%';
    }
  });

  const trend = document.querySelector('#report-trend-chart');
  if (trend) {
    let days = [];
    try { days = JSON.parse(trend.dataset.trend); } catch { /* Exact values remain in the server-rendered table. */ }
    if (Array.isArray(days) && days.every(day => ['detections', 'events'].every(key => Number.isSafeInteger(day[key]) && day[key] >= 0))) {
      const maximum = days.reduce((highest, day) => Math.max(highest, day.detections, day.events), 1);
      const fragment = document.createDocumentFragment();
      for (const day of days) {
        const column = document.createElement('div'); column.className = 'report-trend-day';
        const bars = document.createElement('div'); bars.className = 'report-trend-bars';
        for (const key of ['detections', 'events']) {
          const bar = document.createElement('span'); bar.className = 'report-trend-bar report-series-' + key;
          bar.style.height = (day[key] / maximum * 100) + '%';
          bar.title = day.day + ' · ' + key + ': ' + day[key]; bars.append(bar);
        }
        const label = document.createElement('span'); label.textContent = day.day; label.className = 'report-trend-label';
        column.append(bars, label); fragment.append(column);
      }
      trend.replaceChildren(fragment);
    }
  }

  // Evidence actions use the shared evidence.js dialog and safe URL checks.
})();
