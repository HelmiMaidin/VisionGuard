"use strict";

// Presentation helpers only. Never intercept links or change detector settings.
(() => {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const values = new WeakMap();
  const animations = new Map();
  let scanPending = false;

  function finishCounter(element) {
    const running = animations.get(element);
    if (!running) return;
    cancelAnimationFrame(running.frame);
    running.overlay.remove();
    element.classList.remove('counter-animating');
    animations.delete(element);
  }
  function animateCounter(element) {
    // Keep the true number in the DOM; animate an aria-hidden visual overlay.
    const original = [...element.childNodes]
      .filter(node => !(node.nodeType === 1 && node.classList.contains('counter-visual')))
      .map(node => node.textContent).join('').trim();
    if (values.get(element) === original) return;
    values.set(element, original);
    finishCounter(element);
    if (reducedMotion.matches || !/^\d+(\.\d+)?%?$/.test(original)) return;
    const target = parseFloat(original);
    if (target === 0) return;
    const suffix = original.endsWith('%') ? '%' : '';
    const digits = original.replace('%', '');
    const decimals = digits.includes('.') ? digits.split('.')[1].length : 0;
    const overlay = document.createElement('span');
    overlay.className = 'counter-visual';
    overlay.setAttribute('aria-hidden', 'true');
    element.classList.add('counter-animating');
    element.appendChild(overlay);
    const started = performance.now();
    const running = { overlay, frame: 0 };
    animations.set(element, running);
    function step(now) {
      if (!overlay.isConnected || reducedMotion.matches) { finishCounter(element); return; }
      const progress = Math.min(1, (now - started) / 550);
      const eased = 1 - Math.pow(1 - progress, 3);
      let text = (target * eased).toFixed(decimals);
      if (digits.startsWith('0') && !decimals) text = text.padStart(digits.length, '0');
      overlay.textContent = text + suffix;
      if (progress < 1) running.frame = requestAnimationFrame(step);
      else finishCounter(element);
    }
    running.frame = requestAnimationFrame(step);
  }
  function scanCounters() {
    scanPending = false;
    document.querySelectorAll('.metric > strong').forEach(animateCounter);
  }
  const main = document.querySelector('main');
  if (main) {
    new MutationObserver(records => {
      const meaningful = records.some(record => {
        const target = record.target.nodeType === 1 ? record.target : record.target.parentElement;
        return !target?.closest('.counter-visual');
      });
      if (meaningful && !scanPending) { scanPending = true; requestAnimationFrame(scanCounters); }
    }).observe(main, { childList: true, characterData: true, subtree: true });
  }
  reducedMotion.addEventListener('change', () => {
    if (reducedMotion.matches) [...animations.keys()].forEach(finishCounter);
  });
  scanCounters();

  // A real health check: green means Flask responds, not that camera/AI is on.
  async function refreshHeaderStatus() {
    const badge = document.querySelector('#header-system-status');
    const label = document.querySelector('#header-system-label');
    if (!badge || !label) return;
    try {
      const response = await fetch('/health', { cache: 'no-store', signal: AbortSignal.timeout(5000) });
      const data = await response.json();
      if (!response.ok || data.status !== 'ok') throw new Error('Server unavailable');
      badge.classList.add('is-online');
      badge.classList.remove('is-offline');
      label.textContent = 'Flask Online';
    } catch {
      badge.classList.remove('is-online');
      badge.classList.add('is-offline');
      label.textContent = 'Server Unavailable';
    }
  }
  refreshHeaderStatus();
  let healthTimer = setInterval(refreshHeaderStatus, 30000);
  window.addEventListener('pagehide', () => {
    clearInterval(healthTimer);
    healthTimer = null;
    [...animations.keys()].forEach(finishCounter);
  });
  // BFCache restoration should refresh the badge as well as preserve navigation.
  window.addEventListener('pageshow', event => {
    if (event.persisted) refreshHeaderStatus();
    if (healthTimer === null) healthTimer = setInterval(refreshHeaderStatus, 30000);
  });

  // Reflect the existing playback state instead of changing video controls.
  const indicator = document.querySelector('#live-indicator');
  const playback = document.querySelector('#video-playback-status');
  const camera = document.querySelector('#video-camera-status');
  const stage = document.querySelector('.sample-video-stage');
  function refreshVideoAppearance() {
    if (!indicator || !playback) return;
    const running = playback.textContent.trim() === 'Running';
    const connected = camera?.textContent.trim() === 'Connected';
    indicator.textContent = running ? (document.querySelector('#sample-video-panel')?.dataset.fileSource === 'true' ? 'LIVE · SAMPLE' : 'LIVE · CAMERA') : playback.textContent.trim() === 'Starting' ? 'STARTING' : connected ? 'READY' : camera?.textContent.trim() === 'Waiting' ? 'WAITING' : 'OFFLINE';
    indicator.classList.toggle('is-live', running);
    stage?.classList.toggle('is-running', running);
    camera?.classList.toggle('is-connected', connected);
  }
  if (indicator && playback) {
    const observer = new MutationObserver(refreshVideoAppearance);
    observer.observe(playback, { childList: true, characterData: true, subtree: true });
    if (camera) observer.observe(camera, { childList: true, characterData: true, subtree: true });
    refreshVideoAppearance();
  }
})();
