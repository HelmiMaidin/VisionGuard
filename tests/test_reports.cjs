// Manual-only Reports presentation checks; no server, SQL or real images opened.
const fs = require('fs'), vm = require('vm'), assert = require('assert/strict');
class Node {
  constructor() { this.listeners = {}; this.dataset = {}; this.style = {}; this.children = []; this.textContent = ''; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  contains(node) { return this.children.includes(node); }
}
const page = new Node(), form = new Node(), select = new Node(), trend = new Node(), dialog = new Node();
const target = new Node(), title = new Node(), description = new Node(), feedback = new Node();
let submissions = 0;
form.requestSubmit = () => submissions++;
const rows = [0, 2, 4].map(value => { const row = new Node(); row.dataset.count = String(value); row.fill = new Node(); row.querySelector = () => row.fill; return row; });
const bars = { querySelectorAll: () => rows };
page.querySelectorAll = () => [bars];
trend.dataset.trend = JSON.stringify([{ day:'2026-11-09', detections:4, events:2 }]);
dialog.querySelector = selector => selector === '.snapshot-placeholder' ? target : title;
dialog.showModal = () => { dialog.open = true; };
const nodes = { '#reports-page':page, '#report-filter-form':form, '#report-period':select,
  '#report-trend-chart':trend, '#snapshot-dialog':dialog, '#snapshot-description':description, '#report-feedback':feedback };
const context = { URL, window: { location: { href:'http://localhost:5050/reports', origin:'http://localhost:5050' } },
  document: { querySelector: selector => nodes[selector], createDocumentFragment: () => new Node(), createElement: () => new Node() } };
vm.runInNewContext(fs.readFileSync('static/js/reports.js','utf8'), context);
select.listeners.change(); assert.equal(submissions, 1);
assert.deepEqual(rows.map(row => row.fill.style.width), ['0%', '50%', '100%']);
const column = trend.children[0].children[0];
assert.deepEqual(column.children[0].children.map(bar => bar.style.height), ['100%', '50%']);
console.log('PASS: report filtering, SQL-count bar sizes and trend values. Shared evidence dialog is tested separately.');
