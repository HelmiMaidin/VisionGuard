const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname, '../static/js/browser_compat.js'), 'utf8');
const timers = [];
class LegacySignal {}
class Controller {
  constructor() { this.signal = new LegacySignal(); this.signal.aborted = false; }
  abort(reason) { this.signal.aborted = true; this.signal.reason = reason; }
}
const context = vm.createContext({AbortSignal: LegacySignal, AbortController: Controller,
  DOMException, setTimeout: (callback, delay) => timers.push({callback, delay})});
vm.runInContext('delete Object.hasOwn', context);
vm.runInContext(source, context);
const signal = context.AbortSignal.timeout(5000);
assert.equal(signal.aborted, false);
assert.equal(timers[0].delay, 5000);
timers[0].callback();
assert.equal(signal.aborted, true);
assert.equal(signal.reason.name, 'TimeoutError');
assert.equal(vm.runInContext("Object.hasOwn({value: 1}, 'value')", context), true);
assert.equal(vm.runInContext("Object.hasOwn(Object.create({value: 1}), 'value')", context), false);
assert.throws(() => context.AbortSignal.timeout(-1), {name: 'RangeError'});
const nativeTimeout = () => 'native';
const modern = vm.createContext({AbortSignal: {timeout: nativeTimeout}});
vm.runInContext(source, modern);
assert.equal(modern.AbortSignal.timeout, nativeTimeout);
console.log('PASS: legacy timeout/hasOwn fallback and native implementation preservation');
