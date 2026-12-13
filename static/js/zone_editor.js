"use strict";

// Only zone drawing/control lives here. The video and tracker keep running.
window.ZoneEditor = class ZoneEditor {
  constructor(panel, image) {
    this.panel = panel;
    this.image = image;
    this.stage = image.parentElement;
    this.canvas = document.querySelector('#zone-canvas');
    this.context = this.canvas.getContext('2d');
    this.feedback = document.querySelector('#zone-feedback');
    this.buttons = Object.fromEntries(['set-zone', 'save-zone', 'clear-zone', 'start-monitoring', 'stop-monitoring']
      .map(id => [id, document.getElementById(id)]));
    this.savedZone = null;
    this.draft = null;
    this.editing = false;
    this.monitoring = false;
    this.busy = false;
    this.anchor = null;
    this.revision = -1;
    this.update(JSON.parse(panel.dataset.zoneState));
    this.buttons['set-zone'].addEventListener('click', () => this.beginSetup());
    this.buttons['save-zone'].addEventListener('click', () => this.save());
    this.buttons['clear-zone'].addEventListener('click', () => this.clear());
    this.buttons['start-monitoring'].addEventListener('click', () => this.start());
    this.buttons['stop-monitoring'].addEventListener('click', () => this.stop());
    this.canvas.addEventListener('pointerdown', event => this.pointerDown(event));
    this.canvas.addEventListener('pointermove', event => this.pointerMove(event));
    this.canvas.addEventListener('pointerup', event => this.pointerUp(event));
    this.canvas.addEventListener('pointercancel', () => this.cancelDrag());
    image.addEventListener('load', () => this.layout());
    new ResizeObserver(() => this.layout()).observe(this.stage);
    window.addEventListener('resize', () => this.layout());
    document.addEventListener('fullscreenchange', () => this.layout());
  }

  previewReady() {
    return !this.image.hidden && this.image.naturalWidth > 0 && this.image.naturalHeight > 0;
  }

  // object-fit:contain can leave empty margins inside the img element. Calculate
  // the actual visible image area, rather than treating those margins as video.
  imageBounds() {
    if (!this.previewReady()) return null;
    const box = this.image.getBoundingClientRect();
    const scale = Math.min(box.width / this.image.naturalWidth, box.height / this.image.naturalHeight);
    const width = this.image.naturalWidth * scale;
    const height = this.image.naturalHeight * scale;
    if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) return null;
    return { left: box.left + (box.width - width) / 2, top: box.top + (box.height - height) / 2, width, height };
  }

  point(event) {
    const bounds = this.imageBounds();
    if (!bounds || !Number.isFinite(event.clientX) || !Number.isFinite(event.clientY)) return null;
    return [Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width)),
      Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height))];
  }

  layout() {
    const bounds = this.imageBounds();
    this.canvas.hidden = !bounds || !this.editing;
    if (this.canvas.hidden) return;
    const stage = this.stage.getBoundingClientRect();
    // Absolute positioning starts inside the stage border.
    this.canvas.style.left = `${bounds.left - stage.left - this.stage.clientLeft}px`;
    this.canvas.style.top = `${bounds.top - stage.top - this.stage.clientTop}px`;
    this.canvas.style.width = `${bounds.width}px`;
    this.canvas.style.height = `${bounds.height}px`;
    const ratio = window.devicePixelRatio || 1;
    this.canvas.width = Math.max(1, Math.round(bounds.width * ratio));
    this.canvas.height = Math.max(1, Math.round(bounds.height * ratio));
    this.context.setTransform(ratio, 0, 0, ratio, 0, 0);
    this.draw(bounds);
  }

  draw(bounds = this.imageBounds()) {
    if (!bounds || !this.editing) return;
    const ctx = this.context;
    ctx.clearRect(0, 0, bounds.width, bounds.height);
    if (!this.draft) return;
    const [left, top, right, bottom] = this.draft;
    ctx.fillStyle = 'rgba(72, 216, 255, 0.12)';
    ctx.strokeStyle = '#48d8ff';
    ctx.lineWidth = 2;
    ctx.fillRect(left * bounds.width, top * bounds.height, (right - left) * bounds.width, (bottom - top) * bounds.height);
    ctx.strokeRect(left * bounds.width, top * bounds.height, (right - left) * bounds.width, (bottom - top) * bounds.height);
    ctx.fillStyle = '#d5f5ff';
    ctx.font = '12px sans-serif';
    ctx.fillText('RESTRICTED ZONE · UNSAVED', Math.max(4, Math.min(left * bounds.width, bounds.width - 210)), Math.max(16, top * bounds.height - 7));
  }

  pointerDown(event) {
    if (!this.editing || this.busy || !this.previewReady() || (event.button !== undefined && event.button !== 0)) return;
    event.preventDefault();
    this.anchor = this.point(event);
    if (!this.anchor) return;
    this.pointerId = event.pointerId;
    this.draft = [...this.anchor, ...this.anchor];
    this.canvas.setPointerCapture(event.pointerId);
    this.draw();
    this.updateButtons();
  }

  pointerMove(event) {
    if (!this.anchor || event.pointerId !== this.pointerId) return;
    const end = this.point(event);
    if (!end) { this.cancelDrag(); return; }
    this.draft = [Math.min(this.anchor[0], end[0]), Math.min(this.anchor[1], end[1]),
      Math.max(this.anchor[0], end[0]), Math.max(this.anchor[1], end[1])];
    this.draw();
  }

  pointerUp(event) {
    if (!this.anchor || event.pointerId !== this.pointerId) return;
    this.pointerMove(event);
    if (!this.anchor || !this.draft) return;
    this.anchor = null;
    if (this.canvas.hasPointerCapture(event.pointerId)) this.canvas.releasePointerCapture(event.pointerId);
    const bounds = this.imageBounds();
    if (!bounds) { this.cancelDrag(); return; }
    if ((this.draft[2] - this.draft[0]) * bounds.width < 8 || (this.draft[3] - this.draft[1]) * bounds.height < 8) {
      this.draft = null;
      this.feedback.textContent = 'Draw a rectangle at least 8 × 8 pixels, then save it.';
    } else this.feedback.textContent = 'Rectangle drawn. Click Save Zone before starting monitoring.';
    this.draw();
    this.updateButtons();
  }

  cancelDrag() {
    if (this.pointerId !== undefined && this.canvas.hasPointerCapture(this.pointerId)) {
      this.canvas.releasePointerCapture(this.pointerId);
    }
    this.pointerId = undefined;
    this.anchor = null;
    this.draft = null;
    this.layout();
    this.updateButtons();
  }

  update(data) {
    if (this.busy || !Object.hasOwn(data, 'restricted_zone_coordinates')) return;
    // A delayed status poll must not undo a newer Save/Setup/Start response.
    if (typeof data.zone_revision === 'number') {
      if (data.zone_revision < this.revision) return;
      this.revision = data.zone_revision;
    }
    this.savedZone = data.restricted_zone_coordinates;
    this.monitoring = data.monitoring_enabled;
    if (!data.zone_configuring) { this.editing = false; this.anchor = null; this.draft = null; }
    document.querySelector('#video-zone-status').textContent = { not_set: 'Not Set', ready: 'Ready', active: 'Active' }[data.restricted_zone] || 'Unknown';
    this.updateButtons();
    this.layout();
  }

  updateButtons() {
    for (const button of Object.values(this.buttons)) button.disabled = this.busy;
    this.buttons['save-zone'].disabled = this.busy || !this.editing || !this.draft || !!this.anchor;
    this.buttons['clear-zone'].disabled = this.busy || (!this.savedZone && !this.editing);
    this.buttons['stop-monitoring'].disabled = this.busy || !this.monitoring;
  }

  async request(url, method = 'POST', body = null) {
    this.busy = true;
    this.updateButtons();
    try {
      const response = await fetch(url, { method, cache: 'no-store', signal: AbortSignal.timeout(10000),
        ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Could not update the restricted zone.');
      this.busy = false;
      this.update(data);
      // Keep the existing Live View status fields in sync without another fetch.
      this.panel.dispatchEvent(new CustomEvent('zone-status', { detail: data }));
      return data;
    } catch (error) {
      this.feedback.textContent = `${error.message} Check the server status before continuing.`;
      throw error;
    } finally {
      this.busy = false;
      this.updateButtons();
    }
  }

  async beginSetup() {
    if (!this.previewReady()) { this.feedback.textContent = 'Press Start Video and wait for the camera preview first.'; return; }
    try {
      await this.request(this.panel.dataset.zoneSetupUrl);
      this.editing = true;
      this.draft = this.savedZone ? [...this.savedZone] : null;
      this.feedback.textContent = 'Monitoring paused. Click and drag on the video, then click Save Zone.';
      this.layout(); this.updateButtons();
    } catch { /* The request already displays a useful error. */ }
  }

  async save() {
    if (!this.draft || this.anchor) { this.feedback.textContent = 'Draw a restricted rectangle first.'; return; }
    try {
      await this.request(this.panel.dataset.zoneUrl, 'POST', { zone: this.draft });
      this.feedback.textContent = `Restricted Zone Saved (server confirmed: ${this.savedZone.map(value => Number(value).toFixed(3)).join(', ')}). Click Start Monitoring when ready. The bottom-centre of the person box must enter this rectangle.`;
    } catch { /* Retain the draft for a retry. */ }
  }

  async clear() {
    try {
      await this.request(this.panel.dataset.zoneUrl, 'DELETE');
      this.feedback.textContent = 'Restricted zone cleared. Monitoring stopped.';
    } catch { /* Keep the last confirmed zone. */ }
  }

  async start() {
    if (!this.savedZone) { this.feedback.textContent = 'Please set a restricted zone first.'; return; }
    if (this.editing) { this.feedback.textContent = 'Save the restricted zone before starting monitoring.'; return; }
    if (!this.previewReady()) { this.feedback.textContent = 'Press Start Video to open the camera preview first.'; return; }
    try {
      await this.request(this.panel.dataset.monitorStartUrl);
      this.feedback.textContent = this.monitoring
        ? 'Intrusion monitoring started (server confirmed). Move the bottom-centre of your person box from outside to inside the rectangle.'
        : 'Server has not enabled monitoring. Check Intrusion diagnostics before continuing.';
    } catch { /* Monitoring has not been confirmed as started. */ }
  }

  async stop() {
    try {
      await this.request(this.panel.dataset.monitorStopUrl);
      this.feedback.textContent = 'Monitoring stopped. Camera preview and object tracking continue.';
    } catch { /* The status poll will report the server state. */ }
  }

  previewStopped() {
    this.monitoring = false;
    this.editing = false;
    this.anchor = null;
    this.draft = null;
    document.querySelector('#video-zone-status').textContent = this.savedZone ? 'Ready' : 'Not Set';
    this.layout(); this.updateButtons();
  }
};
