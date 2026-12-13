"use strict";

// Shared by server-rendered history, polled alerts, and the existing snapshot dialog.
(() => {
  const filename = /\/evidence\/(intrusion|loitering|unusual_movement)_\d{8}_\d{6}_track\d+_[0-9a-f]{32}(?:_enhanced)?\.jpg$/;
  function safeURL(value) {
    if (!value) return null;
    try {
      const url = new URL(value, location.href);
      return url.origin === location.origin && filename.test(url.pathname) && !url.search && !url.hash ? url.href : null;
    } catch { return null; }
  }
  function image(url, description) {
    const img = document.createElement('img');
    img.className = 'alert-snapshot-image';
    img.alt = description || 'Saved event evidence';
    img.dataset.evidenceImage = '';
    img.src = url;
    return img;
  }
  function preview(value, description, enhancedValue = null) {
    const url = safeURL(value);
    const element = document.createElement(url ? 'button' : 'span');
    element.className = url ? 'evidence-preview' : 'evidence-empty';
    if (!url) { element.textContent = 'No evidence'; return element; }
    element.type = 'button';
    element.dataset.evidenceUrl = url;
    element.dataset.evidenceDescription = description;
    const img = image(url, description);
    img.loading = 'lazy';
    const label = document.createElement('span'); label.textContent = 'Original Evidence';
    element.append(img, label);
    const enhanced = safeURL(enhancedValue);
    if (!enhanced) return element;
    const group = document.createElement('div');
    const extra = document.createElement('button'); extra.type = 'button';
    extra.textContent = 'Enhanced Evidence'; extra.dataset.evidenceUrl = enhanced;
    extra.dataset.evidenceDescription = 'Enhanced viewing copy. Original evidence is authoritative; missing detail is not reconstructed.';
    group.append(element, extra); return group;
  }
  function open(value, description) {
    const url = safeURL(value);
    const dialog = document.querySelector('#snapshot-dialog');
    if (!url || !dialog) return;
    dialog.querySelector('.snapshot-placeholder').replaceChildren(image(url, description));
    dialog.querySelector('h2').textContent = url.endsWith('_enhanced.jpg') ? 'Enhanced Evidence' : 'Original Evidence';
    document.querySelector('#snapshot-description').textContent = description || 'Saved event evidence';
    if (!dialog.open) dialog.showModal();
  }
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-evidence-url]');
    if (button) open(button.dataset.evidenceUrl, button.dataset.evidenceDescription);
  });
  // Capture-phase error handling also covers dynamically inserted alert thumbnails.
  document.addEventListener('error', event => {
    const img = event.target;
    if (!(img instanceof HTMLImageElement) || !img.hasAttribute('data-evidence-image')) return;
    const empty = document.createElement('span');
    empty.className = 'evidence-empty'; empty.textContent = 'No evidence';
    const previewButton = img.closest('.evidence-preview');
    if (previewButton) previewButton.replaceWith(empty);
    else {
      const button = img.closest('#incident-snapshot');
      if (button) { button.disabled = true; button.replaceChildren(empty); }
      else img.replaceWith(empty);
    }
  }, true);
  window.VisionGuardEvidence = { safeURL, image, preview, open };
})();
