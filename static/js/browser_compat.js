"use strict";

// Load before dashboard scripts. Keep native implementations on newer browsers.
(() => {
  if (typeof Object.hasOwn !== 'function') {
    Object.defineProperty(Object, 'hasOwn', {
      configurable: true, writable: true,
      value: (object, key) => Object.prototype.hasOwnProperty.call(object, key)
    });
  }
  if (typeof AbortSignal !== 'undefined' && typeof AbortController !== 'undefined'
      && typeof AbortSignal.timeout !== 'function') {
    Object.defineProperty(AbortSignal, 'timeout', {
      configurable: true, writable: true,
      value(milliseconds) {
        if (!Number.isInteger(milliseconds) || milliseconds < 0 || milliseconds > 2147483647) {
          throw new RangeError('Timeout must be a non-negative timer duration.');
        }
        const controller = new AbortController();
        setTimeout(() => controller.abort(new DOMException('Request timed out', 'TimeoutError')), milliseconds);
        return controller.signal;
      }
    });
  }
})();
