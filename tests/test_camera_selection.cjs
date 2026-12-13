// Manual-only selector checks, with a simulated DOM and no camera/server access.
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
class Element {
  constructor() { this.value = ''; this.disabled = false; this.listeners = {}; this.options = []; this.textContent = ''; }
  addEventListener(type, callback) { this.listeners[type] = callback; }
  replaceChildren(...options) { this.options = options; this.value = ''; }
  append(option) { this.options.push(option); }
}
const select = new Element(), refresh = new Element(), feedback = new Element();
const panel = { dataset: { camerasUrl: '/api/cameras', cameraSelectUrl: '/api/camera/select' } };
const requests = [];
let available = [{ index: 0, label: 'Camera 0' }, { index: 1, label: 'Camera 1' }];
let failed = false;
const context = {
  window: {}, AbortSignal,
  Option: class { constructor(label, value) { this.label = label; this.value = value; } },
  document: { querySelector: selector => ({ '#camera-source': select, '#refresh-cameras': refresh, '#camera-selection-feedback': feedback })[selector] },
  async fetch(url, options) {
    requests.push({ url, options });
    return { ok: !failed, json: async () => failed ? { success: false, error: 'Stop current camera first.' }
      : { success: true, cameras: available, warnings: [] } };
  }
};
vm.runInNewContext(fs.readFileSync('static/js/camera_selection.js', 'utf8'), context);
const flush = () => new Promise(resolve => setImmediate(resolve));
(async () => {
  const selector = new context.window.CameraSelector(panel);
  await flush();
  assert.equal(requests.length, 1, 'One initial discovery request; no interval polling');
  assert.equal(select.value, '', 'The user must explicitly choose a camera');
  assert.deepEqual(select.options.map(option => option.label), ['Select Camera', 'Camera 0', 'Camera 1']);
  assert.throws(() => selector.selectedIndex(), /Please select a camera first/);
  assert.equal(requests.length, 1);
  select.value = '0'; select.listeners.change();
  assert.equal(selector.selectedIndex(), 0);
  select.value = '1'; assert.equal(selector.selectedIndex(), 1);
  select.value = '1.5'; assert.throws(() => selector.selectedIndex(), /select a camera/);
  select.value = '0';
  assert.equal(requests.length, 1, 'Selection alone makes no camera-start request');
  selector.setLocked(true);
  await selector.refresh();
  assert.equal(requests.length, 1);
  assert(select.disabled && refresh.disabled);
  selector.setLocked(false);
  available = []; await selector.refresh();
  assert.equal(select.value, '');
  assert.match(feedback.textContent, /No cameras detected/);
  failed = true; await selector.refresh();
  assert.match(feedback.textContent, /Stop current camera first/);
  assert.equal(selector.busy, false);
  assert.equal(refresh.disabled, false);
  console.log('PASS: initial bounded discovery, explicit selection, index zero, no automatic monitoring, refresh locking, empty list, and discovery errors.');
})().catch(error => { console.error(error); process.exitCode = 1; });
