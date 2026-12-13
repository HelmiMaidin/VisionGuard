"use strict";

// One discovery on page load, then explicit Refresh only. No device-name guesses.
window.CameraSelector = class CameraSelector {
  constructor(panel) {
    this.panel = panel;
    this.select = document.querySelector('#camera-source');
    this.refreshButton = document.querySelector('#refresh-cameras');
    this.feedback = document.querySelector('#camera-selection-feedback');
    this.busy = false;
    this.locked = false;
    this.refreshButton.addEventListener('click', () => this.refresh());
    this.select.addEventListener('change', () => {
      this.feedback.textContent = this.select.value === '' ? 'Select a camera.'
        : 'Camera ' + this.select.value + ' selected. Press Start Camera; monitoring remains stopped.';
    });
    this.refresh();
  }

  setLocked(locked) {
    this.locked = locked;
    this.select.disabled = locked || this.busy;
    this.refreshButton.disabled = locked || this.busy;
  }

  selectedIndex() {
    if (!/^[0-4]$/.test(this.select.value)) throw new Error('Please select a camera first.');
    return Number(this.select.value); // Index 0 is valid; never use a truthiness check.
  }

  async refresh() {
    if (this.busy || this.locked) return;
    const previous = this.select.value;
    this.busy = true;
    this.setLocked(this.locked);
    this.feedback.textContent = 'Searching for cameras… macOS may request camera permission.';
    try {
      const response = await fetch(this.panel.dataset.camerasUrl, {
        cache: 'no-store', signal: AbortSignal.timeout(20000)
      });
      const data = await response.json();
      if (!response.ok || data.success !== true) throw new Error(data.error || 'Unable to discover cameras.');
      if (!Array.isArray(data.cameras)) throw new Error('Unexpected camera-list response.');
      const indices = [...new Set(data.cameras.filter(camera =>
        Number.isInteger(camera.index) && camera.index >= 0 && camera.index <= 4
      ).map(camera => camera.index))].sort((a, b) => a - b);
      this.select.replaceChildren(new Option('Select Camera', ''));
      for (const index of indices) this.select.append(new Option('Camera ' + index, String(index)));
      this.select.value = indices.some(index => String(index) === previous) ? previous : '';
      this.feedback.textContent = indices.length ? 'Select a camera, then press Start Camera.'
        : 'No cameras detected. Check connection and macOS camera permission, then Refresh Cameras.';
      if (Array.isArray(data.warnings) && data.warnings.length) {
        this.feedback.textContent += ' ' + data.warnings[0]
          + (data.warnings.length > 1 ? ' Other probes also failed or timed out.' : '');
      }
    } catch (error) {
      this.feedback.textContent = error.name === 'TimeoutError' || error.name === 'AbortError'
        ? 'Camera discovery timed out. Wait for probing to finish, then press Refresh Cameras.'
        : error.message + ' Stop any active preview before refreshing.';
      // Retain the last successful list on a request error, not on an empty scan.
    } finally {
      this.busy = false;
      this.setLocked(this.locked);
    }
  }
};
