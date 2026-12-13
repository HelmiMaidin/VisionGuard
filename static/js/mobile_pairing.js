"use strict";

(() => {
  const panel = document.querySelector('#mobile-pairing');
  if (!panel) return;
  const generate = document.querySelector('#generate-pairing-code');
  const refresh = document.querySelector('#refresh-paired-devices');
  const list = document.querySelector('#paired-device-list');
  const feedback = document.querySelector('#mobile-pairing-feedback');
  const codePanel = document.querySelector('#pairing-code-panel');
  const codeOutput = document.querySelector('#pairing-code');
  const expiry = document.querySelector('#pairing-expiry');
  const address = document.querySelector('#pairing-lan-address');
  const qr = document.querySelector('#pairing-qr');
  const qrFeedback = document.querySelector('#pairing-qr-feedback');
  let busy = false, available = false, timer = null, expiresAt = 0;
  const date = value => value ? new Intl.DateTimeFormat('en-GB', {
    timeZone:'Asia/Kuala_Lumpur', dateStyle:'medium', timeStyle:'short'
  }).format(new Date(value)) + ' MYT' : 'Not seen yet';
  const node = (tag, text) => { const value = document.createElement(tag); value.textContent = text; return value; };
  function buttons() {
    generate.disabled = busy || !available; refresh.disabled = busy;
    address.disabled = busy;
    for (const button of list.querySelectorAll('button')) button.disabled = busy || button.dataset.revoked === 'true';
  }
  async function request(url, method='GET', body={}) {
    const response = await fetch(url, { method, cache:'no-store', signal:AbortSignal.timeout(10000),
      ...(method === 'POST' ? { headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) } : {}) });
    const data = await response.json();
    if (!response.ok || data.success !== true) throw new Error(data.message || 'Mobile connection request failed. Please retry.');
    return data;
  }
  function clearCode() {
    clearInterval(timer); timer = null; expiresAt = 0;
    codeOutput.textContent = ''; codePanel.hidden = true;
    qr.removeAttribute('src'); qr.hidden = true; qrFeedback.textContent = '';
  }
  function countdown() {
    const left = Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000));
    expiry.textContent = left ? 'Expires in ' + Math.floor(left/60) + ':' + String(left%60).padStart(2,'0') : 'Code expired. Generate a new code.';
    if (!left) { clearInterval(timer); timer = null; codeOutput.textContent = 'EXPIRED'; qr.removeAttribute('src'); qr.hidden = true; }
  }
  function render(data) {
    if (!data.system || !Array.isArray(data.devices) || !Number.isInteger(data.connected_devices)) throw new Error('Unexpected paired-device response. Refresh to retry.');
    document.querySelector('#pairing-system-name').textContent = data.system.system_name;
    document.querySelector('#pairing-device-count').textContent = data.connected_devices ? 'Connected Devices: ' + data.connected_devices : 'Not Connected';
    const fragment = document.createDocumentFragment();
    for (const device of data.devices) {
      const article = node('article', ''); article.className = 'paired-device';
      article.append(node('h4', device.device_name), node('p', 'Platform: ' + (device.platform === 'ios' ? 'iOS' : 'Android')),
        node('p', 'Status: ' + (device.active ? 'Active' : 'Revoked')), node('p', 'Paired: ' + date(device.paired_at)), node('p', 'Last Seen: ' + date(device.last_seen)));
      const button = node('button', device.active ? 'Revoke' : 'Revoked'); button.type = 'button';
      button.dataset.revoked = String(!device.active); button.disabled = !device.active;
      button.addEventListener('click', () => revoke(device)); article.append(button); fragment.append(article);
    }
    if (!data.devices.length) fragment.append(node('p', 'No phones paired yet. Generate a pairing code to connect one.'));
    list.replaceChildren(fragment);
    if (data.pairing_code_available === false) clearCode();
  }
  async function load() {
    if (busy) return;
    busy = true; buttons();
    try { render(await request(panel.dataset.listUrl)); available = true; feedback.textContent = 'Paired devices updated. Pairing does not enable notifications.'; }
    catch (error) { available = false; feedback.textContent = error.name === 'TimeoutError' ? 'Laptop request timed out. Retry Refresh.' : error.message; }
    finally { busy = false; buttons(); }
  }
  async function revoke(device) {
    if (busy || !window.confirm('Revoke ' + device.device_name + '? This phone must pair again to reconnect.')) return;
    busy = true; buttons();
    try {
      await request(panel.dataset.revokeTemplate.replace('DEVICE_ID', encodeURIComponent(device.device_id)), 'POST');
      render(await request(panel.dataset.listUrl)); available = true;
      feedback.textContent = device.device_name + ' revoked. Its next authenticated request will be rejected.';
    } catch (error) { feedback.textContent = error.message || 'Could not revoke this device. Please refresh and retry.'; }
    finally { busy = false; buttons(); }
  }
  generate.addEventListener('click', async () => {
    if (busy) return;
    busy = true; buttons(); clearCode();
    feedback.textContent = 'Generating pairing code…';
    try {
      const startedAt = Date.now();
      const data = await request(panel.dataset.generateUrl, 'POST', address.value.trim() ? {address:address.value.trim()} : {});
      if (!/^VG-[A-Z2-9]{4}-[A-Z2-9]{4}$/.test(data.pairing_code) || !Number.isFinite(data.expires_in) || data.expires_in <= 0) throw new Error('Unexpected pairing code response. Generate another code.');
      codeOutput.textContent = data.pairing_code;
      if (typeof data.qr_image === 'string' && data.qr_image.startsWith('data:image/svg+xml;base64,')) {
        qr.src = data.qr_image; qr.hidden = false;
        qrFeedback.textContent = 'Scan in the VisionGuard app. This QR expires with the manual code.';
      } else qrFeedback.textContent = data.qr_warning || 'Manual code ready. Enter the laptop LAN address above to include a QR next time.';
      // Server provides remaining lifetime; the laptop/browser clocks need not agree.
      expiresAt = startedAt + data.expires_in * 1000; codePanel.hidden = false;
      countdown(); timer = setInterval(countdown, 1000);
      feedback.textContent = 'Enter this code in the VisionGuard app. A successful pairing uses it once.';
    } catch (error) { feedback.textContent = error.message || 'Could not generate a code. Please retry.'; }
    finally { busy = false; buttons(); }
  });
  refresh.addEventListener('click', load);
  window.addEventListener('pagehide', clearCode);
  window.addEventListener('pageshow', event => { if (event.persisted) load(); });
  load();
})();
