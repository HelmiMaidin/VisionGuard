"use strict";

(() => {
  const form = document.querySelector('#settings-form');
  if (!form) return;
  const fields = document.querySelector('#settings-fields');
  const feedback = document.querySelector('#settings-feedback');
  const reload = document.querySelector('#reload-settings');
  const save = document.querySelector('#save-settings');
  const names = ['detection_confidence', 'loitering_threshold', 'unusual_movement_threshold', 'low_light_mode'];
  let busy = false;
  let loaded = false;
  let original = {};

  function fill(values) {
    if (!values || names.some(name => !Object.hasOwn(values, name))) {
      throw new Error('Settings response is incomplete. Please reload saved settings.');
    }
    names.forEach(name => { form.elements.namedItem(name).value = values[name]; });
    original = { ...values };
    loaded = true;
  }

  function setBusy(value) {
    busy = value;
    fields.disabled = value || !loaded;
    reload.disabled = value;
    form.setAttribute('aria-busy', String(value));
  }

  async function requestSettings(options = {}) {
    const response = await fetch(form.dataset.api, {
      cache: 'no-store', signal: AbortSignal.timeout(15000), ...options
    });
    let data;
    try { data = await response.json(); }
    catch { throw new Error(`Settings server returned HTTP ${response.status} without valid JSON.`); }
    return { response, data };
  }

  async function load() {
    if (busy) return;
    setBusy(true);
    feedback.textContent = 'Loading saved settings…';
    try {
      const { response, data } = await requestSettings();
      if (data.settings) fill(data.settings);
      if (!response.ok) throw new Error(data.error || data.warning || 'Could not load saved settings.');
      feedback.textContent = data.warning || 'Saved settings loaded.';
    } catch (error) {
      feedback.textContent = `${error.message} ${loaded ? 'Displayed values are the last available values. Retry Save when storage is available.' : 'Use Reload Saved Settings to retry.'}`;
    } finally { setBusy(false); }
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy || !loaded || !form.reportValidity()) return;
    const values = Object.fromEntries(names.map(name => [name, name === 'low_light_mode'
      ? form.elements.namedItem(name).value : Number(form.elements.namedItem(name).value)]));
    if (!Number.isFinite(values.detection_confidence) || values.detection_confidence < 0.10 || values.detection_confidence > 0.95 ||
        !Number.isFinite(values.loitering_threshold) || values.loitering_threshold < 1 || values.loitering_threshold > 3600 ||
        !Number.isFinite(values.unusual_movement_threshold) || values.unusual_movement_threshold < 1 || values.unusual_movement_threshold > 10000) {
      feedback.textContent = 'Confidence: 0.10–0.95; loitering: 1–3600 seconds; movement: 1–10000 processed pixels/second.';
      return;
    }
    const changes = Object.fromEntries(Object.entries(values).filter(([name, value]) => value !== original[name]));
    if (!Object.keys(changes).length) {
      feedback.textContent = 'No settings changed.';
      return;
    }
    setBusy(true);
    save.textContent = 'Saving Settings…';
    feedback.textContent = 'Saving settings…';
    try {
      const { response, data } = await requestSettings({ method: 'PUT',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes) });
      if (!response.ok) throw new Error(data.error || 'Settings could not be saved.');
      fill(data.settings);
      feedback.textContent = 'Settings saved successfully. Applied to ongoing processing; no monitoring restart is needed.';
    } catch (error) {
      feedback.textContent = `${error.message} Your entries are kept here. Reload saved settings to confirm the stored values before retrying.`;
    } finally { save.textContent = 'Save Settings'; setBusy(false); }
  });
  reload.addEventListener('click', load);
  load();
})();
