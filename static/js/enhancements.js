"use strict";

// Presentation only: clock and a chart whose values are supplied by SQLite.
const openedAt = performance.now();
const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
function updateClock() {
  const now = new Date();
  $('#local-date').textContent = now.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
  $('#local-time').textContent = now.toLocaleTimeString('en-US', { hour12: true });
  $('#clock-zone').textContent = localZone;
  const seconds = Math.floor((performance.now() - openedAt) / 1000);
  const pad = value => String(value).padStart(2, '0');
  $('#system-uptime').textContent = 'Dashboard Uptime: ' + pad(Math.floor(seconds / 3600)) + ':' + pad(Math.floor(seconds / 60) % 60) + ':' + pad(seconds % 60);
}
function renderActivityChart() {
  const chart = $('#activity-chart');
  if (!chart) return;
  let hours;
  try { hours = JSON.parse(chart.dataset.storedActivity); } catch { return; }
  if (!Array.isArray(hours) || !hours.every(hour =>
      ['humans', 'vehicles', 'abnormal'].every(key => Number.isSafeInteger(hour[key]) && hour[key] >= 0))) return;
  const maximum = Math.max(1, ...hours.flatMap(hour => [hour.humans, hour.vehicles, hour.abnormal]));
  const fragment = document.createDocumentFragment();
  for (const hour of hours) {
    const column = document.createElement('div'); column.className = 'chart-hour';
    const bars = document.createElement('div'); bars.className = 'chart-bars';
    for (const category of ['humans', 'vehicles', 'abnormal']) {
      const bar = document.createElement('span'); bar.className = 'chart-bar ' + category;
      bar.style.height = (hour[category] / maximum * 100) + '%';
      bar.title = category + ': ' + hour[category]; bars.append(bar);
    }
    const label = document.createElement('span'); label.textContent = hour.hour;
    column.append(bars, label); fragment.append(column);
  }
  chart.replaceChildren(fragment);
}
updateClock(); renderActivityChart();
setInterval(updateClock, 1000);
// Counts, chart and history refresh through Flask page navigation or refresh.
// Existing alerts.js independently polls stored alerts every five seconds.
setInterval(loadSystemStatus, 15000);
