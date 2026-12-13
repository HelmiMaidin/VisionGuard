// Manual-only UI checks: node tests/test_record_deletion.cjs (simulated DOM).
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
class Element {
  constructor() { this.listeners = {}; this.dataset = {}; this.checked = false; this.disabled = false; this.hidden = false; this.textContent = ''; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  async emit(type, event = {}) { for (const fn of this.listeners[type] || []) await fn({ target: this, ...event }); }
  focus() {}
  showModal() { this.open = true; }
  close() { this.open = false; this.emit('close'); }
}
const elements = new Map();
const get = key => { if (!elements.has(key)) elements.set(key, new Element()); return elements.get(key); };
const panel = new Element();
panel.dataset = { recordCollection: 'detections', deleteUrl: '/api/detections/delete', deleteAllUrl: '/api/detections/delete-all' };
const boxes = [1, 2, 3].map(id => {
  const box = new Element(); box.value = String(id); box.row = { hidden: false };
  box.closest = () => box.row; box.matches = selector => selector === '[data-record-select]'; return box;
});
panel.querySelector = key => get(key);
panel.querySelectorAll = () => boxes;
let reloaded = 0, fail = false;
const requests = [], busyStates = [];
const window = { dispatchEvent(event) { busyStates.push(event.detail.busy); }, location: { reload() { reloaded++; } } };
const storage = new Map();
const context = { window, document: { querySelector: get, querySelectorAll: () => [panel] },
  sessionStorage: { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value), removeItem: key => storage.delete(key) },
  CustomEvent: class { constructor(type, options) { this.type = type; this.detail = options.detail; } }, AbortSignal,
  async fetch(url, options) {
    const body = JSON.parse(options.body); requests.push({ url, options, body });
    return { ok: !fail, json: async () => fail ? { error: 'Test storage failure' } : { deleted: body.ids?.length || 3, linked_alerts_deleted: 0 } };
  }
};
vm.runInNewContext(fs.readFileSync('static/js/record_deletion.js', 'utf8'), context);
const top = get('[data-select-all]'), selected = get('[data-delete-selected]'), all = get('[data-delete-all]');
const dialog = get('#record-delete-dialog'), confirm = get('#record-delete-confirm'), cancel = get('#record-delete-cancel');
const acknowledge = get('#record-delete-confirmation');
(async () => {
  assert.equal(selected.disabled, true);
  assert.equal(all.disabled, false);
  boxes[2].row.hidden = true;
  top.checked = true; await top.emit('change');
  assert.deepEqual(boxes.map(box => box.checked), [true, true, false]);
  assert.equal(selected.disabled, false);
  boxes[1].row.hidden = true; await panel.emit('stored-records-updated');
  assert.deepEqual(boxes.map(box => box.checked), [true, false, false]);
  top.checked = false; await top.emit('change');
  assert.equal(selected.disabled, true);
  await all.emit('click');
  assert.equal(dialog.open, true);
  assert.equal(confirm.disabled, true);
  assert.match(get('#record-delete-description').textContent, /cannot be undone/);
  await confirm.emit('click'); assert.equal(requests.length, 0);
  await cancel.emit('click'); assert.equal(dialog.open, false);
  assert.equal(requests.length, 0);
  boxes[0].checked = true; await panel.emit('change', { target: boxes[0] });
  await selected.emit('click');
  assert.equal(confirm.disabled, false);
  fail = true; await confirm.emit('click');
  assert.deepEqual(requests[0].body, { ids: [1], confirmation: 'DELETE_SELECTED' });
  assert.equal(requests[0].url, '/api/detections/delete');
  assert.equal(requests[0].options.method, 'POST');
  assert.equal(reloaded, 0);
  assert.equal(dialog.open, true);
  assert.match(get('#record-delete-error').textContent, /Test storage failure/);
  await cancel.emit('click');
  fail = false;
  await all.emit('click'); acknowledge.checked = true; await acknowledge.emit('change');
  assert.equal(confirm.disabled, false);
  await confirm.emit('click');
  assert.equal(requests[1].url, '/api/detections/delete-all');
  assert.deepEqual(requests[1].body, { confirmation: 'DELETE_ALL' });
  assert.equal(reloaded, 1);
  assert(busyStates.includes(true) && busyStates.includes(false));
  console.log('PASS: visible selection, deselection, Cancel, strong Delete All confirmation, selected payload, error handling, and successful refresh.');
})().catch(error => { console.error(error); process.exitCode = 1; });
