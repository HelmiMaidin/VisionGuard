// Verify search/filter interactions on stored rows without a browser dependency.
const fs = require('fs');
const vm = require('vm');
const assert = require('assert/strict');
function control(value) { return { value, handlers:{}, addEventListener(event, fn) { this.handlers[event]=fn; } }; }
const search=control(''), filter=control('all'), empty={}, count={};
const rows=[
  {dataset:{recordKind:'Intrusion'},textContent:'Intrusion High Person ID 1 Mac Camera New',hidden:false},
  {dataset:{recordKind:'Loitering'},textContent:'Loitering Medium Person ID 2 Stored Camera New',hidden:false},
];
const nodes={'[data-record-search]':search,'[data-record-filter]':filter,'[data-record-empty]':empty,'[data-record-count]':count};
const panel={querySelector:key=>nodes[key],querySelectorAll:()=>rows,dispatchEvent() {}};
const context={CustomEvent:class {constructor(type){this.type=type;}},document:{querySelectorAll:()=>[panel]}};
vm.runInNewContext(fs.readFileSync('static/js/records.js','utf8'),context);
assert.equal(count.textContent,'Showing 2 of 2 loaded SQLite records');
filter.value='Intrusion';filter.handlers.change();
assert.deepEqual(rows.map(row=>row.hidden),[false,true]);
search.value='stored camera';search.handlers.input();
assert.equal(empty.hidden,false);
filter.value='all';filter.handlers.change();
assert.deepEqual(rows.map(row=>row.hidden),[true,false]);
search.value='';search.handlers.input();
assert.deepEqual(rows.map(row=>row.hidden),[false,false]);
assert.equal(empty.hidden,true);
console.log('PASS: SQLite table search, type filtering, combined filters, empty state, counts, and reset (simulated DOM).');
