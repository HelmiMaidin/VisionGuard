"use strict";

// Runs before CSS: use a saved preference, otherwise retain VisionGuard's dark default.
(() => {
  const storageKey = 'visionguard-theme';
  const root = document.documentElement;
  let preference = 'dark';
  let transitionTimer;
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved === 'light' || saved === 'dark') preference = saved;
  } catch { /* Storage can be blocked; switching must still work in this tab. */ }
  root.dataset.theme = preference;

  function updateButton() {
    const button = document.querySelector('#theme-toggle');
    if (!button) return;
    const light = root.dataset.theme === 'light';
    button.setAttribute('aria-pressed', String(light));
    button.title = light ? 'Switch to dark mode' : 'Switch to light mode';
    document.querySelector('#theme-label').textContent = light ? 'Light' : 'Dark';
  }
  function applyTheme(theme) {
    clearTimeout(transitionTimer);
    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      root.classList.add('theme-changing');
      transitionTimer = setTimeout(() => root.classList.remove('theme-changing'), 350);
    } else root.classList.remove('theme-changing');
    root.dataset.theme = theme;
    updateButton();
  }
  function bindThemeControl() {
    updateButton();
    document.querySelector('#theme-toggle')?.addEventListener('click', () => {
      const theme = root.dataset.theme === 'light' ? 'dark' : 'light';
      applyTheme(theme);
      try { localStorage.setItem(storageKey, theme); } catch { /* Keep the tab usable. */ }
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bindThemeControl, { once:true });
  else bindThemeControl();
  window.addEventListener('storage', event => {
    if (event.key === storageKey || event.key === null) applyTheme(event.newValue === 'light' ? 'light' : 'dark');
  });
})();

// Visual transitions between real Flask URLs; never fetch or swap page HTML.
function initializePresentation() {
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const overlay = document.querySelector('#page-transition');
  const main = document.querySelector('main');
  const paths = new Set(['/', '/live', '/detections', '/alerts', '/history', '/reports', '/settings', '/users']);
  let destination = null;
  let exitTimer = null;
  let recoveryTimer = null;
  let entranceTimer = null;

  function resetTransition() {
    clearTimeout(exitTimer);
    clearTimeout(recoveryTimer);
    clearTimeout(entranceTimer);
    exitTimer = recoveryTimer = entranceTimer = null;
    destination = null;
    document.body.classList.remove('page-leaving', 'page-entering');
    main?.removeAttribute('aria-busy');
    if (overlay) overlay.hidden = true;
  }
  function enterPage() {
    resetTransition();
    if (motion.matches) return;
    document.body.classList.add('page-entering');
    entranceTimer = setTimeout(() => document.body.classList.remove('page-entering'), 340);
  }
  function followLink() {
    if (!destination) return;
    try { window.location.assign(destination); }
    catch { resetTransition(); }
  }
  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || motion.matches) return;
    const link = event.target.closest?.('.sidebar a[href], .notification-link[href]');
    if (!link || link.hasAttribute('download') || (link.target && link.target !== '_self') || !overlay) return;
    const target = new URL(link.href, window.location.href);
    if (target.origin !== window.location.origin || !paths.has(target.pathname) || target.hash) return;
    if (target.href === window.location.href) return;
    // Only this bounded exit animation defers the real link; forms and video
    // controls keep their own handlers. Modified clicks keep native tab behavior.
    event.preventDefault();
    if (destination) return;
    destination = target.href;
    document.body.classList.remove('page-entering');
    document.body.classList.add('page-leaving');
    main?.setAttribute('aria-busy', 'true');
    overlay.hidden = false;
    exitTimer = setTimeout(followLink, 160);
    // Restore the current page if navigation is blocked or never completes.
    // This is a recovery timeout, not a minimum loading-screen duration.
    recoveryTimer = setTimeout(resetTransition, 8000);
  });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', enterPage, { once:true });
  else enterPage();
  window.addEventListener('pageshow', event => { if (event.persisted) enterPage(); });
  window.addEventListener('pagehide', () => { clearTimeout(exitTimer); clearTimeout(recoveryTimer); });
  motion.addEventListener('change', () => {
    if (!motion.matches) return;
    if (destination) followLink();
    resetTransition();
  });

  // Presentation of existing status text only: no API or video logic changes.
  const statusElements = ['#video-camera-status', '#video-playback-status', '#video-ai-status',
    '#video-tracking-status', '#video-reid-status', '#video-behaviour-status', '#video-low-light-status',
    '#video-low-light-mode', '#video-intrusion-status', '#video-loitering-detection',
    '#video-loitering-status', '#video-movement-detection', '#video-movement-status', '#database-status']
    .map(selector => document.querySelector(selector)).filter(Boolean);
  statusElements.forEach(element => element.classList.add('vg-status'));
  function updateStatusTones() {
    for (const element of statusElements) {
      const text = element.textContent.trim().toLowerCase();
      const detected = /^(intrusion|loitering|unusual movement) detected$/.test(text);
      const tone = detected ? (element.id === 'video-intrusion-status' ? 'critical' : element.id === 'video-movement-status' ? 'unusual' : 'warning')
        : /error|unavailable|offline|failed|fallback/.test(text) ? 'error'
        : /^(connected|running|active|normal|on)(\s*·|$)|^yolov8 active$/.test(text) ? 'online'
        : /^(auto|off|not required)$/.test(text) ? 'info' : 'waiting';
      element.dataset.uiTone = tone;
      // Only the affected badge pulses once when an incident begins; never flash video.
      element.classList.toggle('vg-alert-active', detected);
    }
  }
  if (statusElements.length) {
    const observer = new MutationObserver(updateStatusTones);
    statusElements.forEach(element => observer.observe(element, { childList:true, characterData:true, subtree:true }));
    updateStatusTones();
  }
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initializePresentation, { once:true });
else initializePresentation();
