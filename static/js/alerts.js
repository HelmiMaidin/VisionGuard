"use strict";

// Internal web alerts only. Polling never opens or changes the camera.
(() => {
  const root = document.querySelector('[data-real-alert-system]');
  if (!root) return;
  const api = root.dataset.alertApi;
  const list = document.querySelector('#real-alert-list');
  const limit = Number(list?.dataset.alertLimit) || 100;
  const pollInterval = Math.max(2000, Number(root.dataset.alertPollInterval) || 5000);
  const rawCursor = root.dataset.alertCursor;
  let cursor = rawCursor !== '' && Number.isSafeInteger(Number(rawCursor)) ? Number(rawCursor) : null;
  let records = [];
  let signature = null;
  let pollController = null;
  let timer = null;
  let generation = 0;
  let reviewing = false;
  let deleting = false;
  let stopped = false;
  let detailGeneration = 0;
  let detailRecord = null;
  const toastTimers = new Map();
  const formatter = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kuala_Lumpur', year: 'numeric', month: 'short', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false
  });
  const node = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = String(text);
    return element;
  };
  function behaviours(record) {
    const values = Array.isArray(record.behaviours) ? record.behaviours : String(record.event_type || '').split(',').map(value => value.trim());
    return ['Intrusion', 'Loitering', 'Unusual Movement'].filter(name => values.includes(name));
  }
  function behaviourTags(record) {
    const tags = node('span', 'behaviour-tags');
    tags.setAttribute('aria-label', 'Detected behaviours');
    for (const name of behaviours(record)) tags.append(node('span', 'badge neutral', name));
    return tags;
  }
  function timeLabel(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : formatter.format(date) + ' MYT';
  }
  function severity(record) {
    return ['High', 'Medium', 'Low'].includes(record.severity) ? record.severity : 'Medium';
  }
  function setText(selector, value) {
    const element = document.querySelector(selector);
    if (element && element.textContent !== String(value)) element.textContent = String(value);
  }
  function reportError(message) {
    const feedback = document.querySelector('#alert-service-feedback');
    if (feedback) { feedback.hidden = false; feedback.textContent = message; }
  }
  function updateCounts(data) {
    setText('#alert-sidebar-count', data.new_count);
    setText('#real-alert-count', data.new_count);
    setText('#abnormal-activity-count', data.abnormal_count);
    setText('#abnormal-activity-note', 'Stored incidents · all time');
    document.querySelector('#alert-sidebar-count')?.setAttribute('aria-label', data.new_count + ' new alerts');
    const feedback = document.querySelector('#alert-service-feedback');
    if (feedback) feedback.hidden = true;
  }
  async function request(url, options = {}) {
    const response = await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(8000), ...options });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'Alert request failed. Please retry.');
    return data;
  }
  function renderRecords(nextRecords) {
    records = nextRecords;
    if (!list) return;
    const nextSignature = JSON.stringify(records);
    if (signature === nextSignature) return;
    signature = nextSignature;
    // Update existing notifications/details without adding another toast for this ID.
    for (const record of records) {
      for (const toast of document.querySelectorAll('[data-incident-alert]')) {
        if (toast.dataset.incidentAlert === String(record.id)) {
          toast.querySelector('strong').textContent = 'Track ' + record.tracking_id + ' · ' + behaviours(record).join(' • ');
          toast.querySelector('p').textContent = record.message;
        }
      }
      if (detailRecord?.id === record.id && document.querySelector('#details-dialog')?.open) displayDetails(record);
    }
    const selected = new Set([...list.querySelectorAll('[data-record-select]:checked')].map(box => box.value));
    const fragment = document.createDocumentFragment();
    for (const record of records.slice(0, limit)) {
      const level = severity(record);
      const article = node('article', 'alert-item');
      article.dataset.severity = level.toLowerCase();
      if (list.closest('[data-record-collection]')) {
        const label = node('label', 'record-select-control');
        const checkbox = node('input'); checkbox.type = 'checkbox'; checkbox.value = String(record.id);
        checkbox.dataset.recordSelect = ''; checkbox.checked = selected.has(String(record.id));
        checkbox.setAttribute('aria-label', 'Select alert ' + record.id);
        label.append(checkbox); article.append(label);
      }
      const symbol = node('span', 'alert-symbol ' + (level === 'High' ? 'red' : level === 'Medium' ? 'amber' : 'blue'),
        behaviours(record).includes('Intrusion') ? '⌖' : behaviours(record).includes('Loitering') ? '◷' : '↝');
      symbol.setAttribute('aria-hidden', 'true');
      const content = node('div');
      content.append(node('h3', '', 'Track ' + record.tracking_id + ' · Incident'), behaviourTags(record), node('p', '', record.message),
        node('div', 'alert-meta', 'Person ID ' + record.tracking_id + ' · ' + record.camera_source + ' · ' + timeLabel(record.timestamp)));
      const actions = node('div', 'alert-actions');
      const detail = node('button', '', 'View Details');
      detail.type = 'button'; detail.dataset.alertDetail = record.id;
      const review = node('button', '', record.status === 'Reviewed' ? 'Reviewed' : 'Mark as Reviewed');
      review.type = 'button'; review.dataset.alertReview = record.id; review.disabled = record.status === 'Reviewed';
      actions.append(node('span', 'badge severity-' + level.toLowerCase(), level),
        node('span', 'badge ' + (record.status === 'Reviewed' ? 'status-normal' : 'status-new'), record.status), detail, review);
      content.append(window.VisionGuardEvidence.preview(record.snapshot_url,
        record.event_type + ' · Person ID ' + record.tracking_id + ' · ' + record.camera_source + ' · ' + timeLabel(record.timestamp), record.enhanced_snapshot_url));
      content.append(actions); article.append(symbol, content); fragment.append(article);
    }
    if (!records.length) fragment.append(node('p', 'inline-feedback', list.closest('[data-record-collection]') ? 'No records available.' : 'No alerts recorded yet.'));
    list.replaceChildren(fragment);
    list.closest('[data-record-collection]')?.dispatchEvent(new CustomEvent('stored-records-updated'));
  }
  function dismissToast(toast) {
    clearTimeout(toastTimers.get(toast)); toastTimers.delete(toast); toast.remove();
  }
  function showToast(record) {
    const container = document.querySelector('#security-toasts');
    if (!container) return;
    while (container.children.length >= 3) dismissToast(container.firstElementChild);
    const toast = node('article', 'security-toast severity-' + severity(record).toLowerCase());
    toast.setAttribute('role', 'status');
    toast.dataset.incidentAlert = String(record.id);
    const content = node('div');
    content.append(node('span', 'eyebrow', 'VISIONGUARD ALERT'),
      node('strong', '', 'Track ' + record.tracking_id + ' · ' + behaviours(record).join(' • ')), node('p', '', record.message),
      node('small', '', 'Person ID ' + record.tracking_id + ' · ' + record.camera_source + ' · ' + timeLabel(record.timestamp)));
    const dismiss = node('button', '', '×');
    dismiss.type = 'button'; dismiss.setAttribute('aria-label', 'Dismiss ' + record.event_type + ' notification');
    dismiss.addEventListener('click', () => dismissToast(toast));
    toast.append(content, dismiss); container.append(toast);
    toastTimers.set(toast, setTimeout(() => dismissToast(toast), 7000));
  }
  async function refresh() {
    if (stopped || document.hidden || pollController || reviewing || deleting) return;
    clearTimeout(timer);
    const controller = new AbortController();
    pollController = controller;
    const version = generation;
    const deadline = setTimeout(() => controller.abort('timeout'), 8000);
    try {
      const query = new URLSearchParams({ limit: String(limit) });
      if (cursor !== null) query.set('after_id', String(cursor));
      const data = await request(api + '?' + query, { signal: controller.signal });
      if (version !== generation || controller.signal.aborted || stopped) return;
      if (!Array.isArray(data.alerts) || !Array.isArray(data.new_alerts)
          || !['new_count', 'abnormal_count', 'latest_id', 'next_cursor'].every(key => Number.isSafeInteger(data[key]) && data[key] >= 0)) {
        throw new Error('Unexpected alert response. Please refresh or retry.');
      }
      renderRecords(data.alerts); updateCounts(data);
      if (data.storage_warning) reportError(data.storage_warning);
      for (const record of data.new_alerts) showToast(record);
      cursor = Math.min(data.next_cursor, data.latest_id);
    } catch (error) {
      if (!controller.signal.aborted || controller.signal.reason === 'timeout') {
        reportError(error.message || 'Alerts temporarily unavailable. Camera processing is independent.');
      }
    } finally {
      clearTimeout(deadline);
      if (pollController === controller) {
        pollController = null;
        if (!stopped && !reviewing && !deleting && !document.hidden) timer = setTimeout(refresh, pollInterval);
      }
    }
  }
  function snapshotURL(record) {
    return window.VisionGuardEvidence.safeURL(record.snapshot_url);
  }
  function displayDetails(record) {
    const dialog = document.querySelector('#details-dialog');
    const target = document.querySelector('#alert-details');
    if (!dialog || !target) return;
    detailRecord = record;
    delete dialog.dataset.eventId; // Prevent the old demo snapshot handler from using a real ID.
    const fields = [
      ['Alert ID', record.id], ['Related Event ID', record.event_id], ['Detected Behaviours', behaviours(record).join(' • ')],
      ['Timestamp', timeLabel(record.timestamp)], ['Person / Tracking ID', record.tracking_id],
      ['Camera Source', record.camera_source], ['Severity', severity(record)], ['Status', record.status],
      ['Message', record.message], ['Detection Confidence', record.confidence == null ? '—' : (record.confidence * 100).toFixed(1) + '%'],
      ['Dwell Time', record.dwell_time == null ? '—' : record.dwell_time + ' seconds'],
      ['Movement', record.movement_value == null ? '—' : record.movement_value + ' px/s']
    ];
    const details = node('dl', 'incident-fields');
    for (const [label, value] of fields) { const field = node('div'); field.append(node('dt', '', label), node('dd', '', value)); details.append(field); }
    const enhanced = window.VisionGuardEvidence.safeURL(record.enhanced_snapshot_url);
    if (enhanced) {
      const action = node('button', '', 'Enhanced Evidence'); action.type = 'button';
      action.dataset.evidenceUrl = enhanced;
      action.dataset.evidenceDescription = 'Enhanced viewing copy. Original is authoritative; missing detail is not reconstructed.';
      details.append(action);
    }
    target.replaceChildren(details);
    const button = document.querySelector('#incident-snapshot');
    const imageURL = snapshotURL(record);
    button.disabled = !imageURL;
    if (imageURL) {
      const image = window.VisionGuardEvidence.image(imageURL, 'Saved evidence for alert ' + record.id);
      button.replaceChildren(image, node('span', '', 'Original Evidence'));
    } else button.replaceChildren(node('strong', '', 'No evidence'));
    if (!dialog.open) dialog.showModal();
  }
  async function openDetails(id) {
    const version = ++detailGeneration;
    try {
      const data = await request(api + '/' + encodeURIComponent(id));
      if (version === detailGeneration && !stopped) displayDetails(data.alert);
    } catch (error) { reportError(error.message); }
  }
  async function reviewAlert(id, button) {
    if (deleting) return;
    if (reviewing) { setText('#alerts-feedback', 'An alert review is being saved. Please retry in a moment.'); return; }
    reviewing = true; generation++;
    clearTimeout(timer); pollController?.abort('review'); pollController = null;
    button.disabled = true; button.textContent = 'Saving…';
    try {
      const data = await request(api + '/' + encodeURIComponent(id) + '/review', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}'
      });
      updateCounts(data);
      if (signature !== null) {
        signature = null;
        renderRecords(records.map(record => record.id === data.alert.id ? data.alert : record));
      } else {
        // Preserve server-rendered cards if the very first poll has not completed yet.
        button.textContent = 'Reviewed';
        const status = button.parentElement.querySelector('.status-new');
        if (status) { status.textContent = 'Reviewed'; status.className = 'badge status-normal'; }
      }
      if (detailRecord?.id === data.alert.id && document.querySelector('#details-dialog').open) displayDetails(data.alert);
      setText('#alerts-feedback', 'Alert ' + id + ' marked as Reviewed in SQLite.');
    } catch (error) {
      button.disabled = false; button.textContent = 'Mark as Reviewed';
      reportError(error.message);
    } finally { reviewing = false; refresh(); }
  }
  list?.addEventListener('click', event => {
    const detail = event.target.closest('[data-alert-detail]');
    const review = event.target.closest('[data-alert-review]');
    if (detail) openDetails(detail.dataset.alertDetail);
    if (review && !review.disabled) reviewAlert(review.dataset.alertReview, review);
  });
  document.querySelector('#incident-snapshot')?.addEventListener('click', () => {
    if (!detailRecord || !snapshotURL(detailRecord)) return;
    window.VisionGuardEvidence.open(snapshotURL(detailRecord),
      'Alert ' + detailRecord.id + ' · ' + detailRecord.event_type + ' · ' + detailRecord.camera_source);
  });
  window.addEventListener('pagehide', () => {
    stopped = true; generation++; clearTimeout(timer); pollController?.abort('pagehide'); pollController = null;
    for (const toast of [...toastTimers.keys()]) dismissToast(toast);
  });
  window.addEventListener('pageshow', event => { if (event.persisted) { stopped = false; refresh(); } });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { clearTimeout(timer); pollController?.abort('hidden'); }
    else refresh();
  });
  window.addEventListener('record-deletion-state', event => {
    deleting = event.detail.busy;
    generation++; clearTimeout(timer); pollController?.abort('deletion'); pollController = null;
    if (!deleting) refresh();
  });
  refresh();
})();
