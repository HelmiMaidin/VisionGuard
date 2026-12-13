"use strict";

// Stored operational data/settings use Flask. Only demo users remain here.
const $ = selector => document.querySelector(selector);
// Shared scripts bind only controls rendered by the current Flask page.
const on = (selector, type, handler) => $(selector)?.addEventListener(type, handler);
let users = [{ id: 1, username: 'demo_admin', role: 'Admin', status: 'Active' }, { id: 2, username: 'demo_viewer', role: 'Viewer', status: 'Active' }];
let nextUserId = 3;
let editingUserId = null;
let deletingUserId = null;
const escapeHtml = value => String(value).replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
function feedback(message) { $('#app-feedback').hidden = false; $('#app-feedback').textContent = message; }
function statusBadge(status) {
  const tone = ['Reviewed', 'Normal', 'Active'].includes(status) ? 'status-normal' : status === 'New' ? 'status-new' : 'status-review';
  return `<span class="badge ${tone}">${escapeHtml(status)}</span>`;
}
function renderUsers() {
  if (!$('#user-rows')) return;
  $('#user-rows').innerHTML = users.map(user => `<tr><td>${escapeHtml(user.username)}</td><td>${escapeHtml(user.role)}</td><td>${statusBadge(user.status)}</td><td><div class="action-bar"><button data-edit-user="${user.id}">Edit<span class="sr-only"> ${escapeHtml(user.username)}</span></button><button data-delete-user="${user.id}">Delete<span class="sr-only"> ${escapeHtml(user.username)}</span></button></div></td></tr>`).join('') || '<tr><td colspan="4">No demo users. Choose Add User to create one.</td></tr>';
}
on('#close-snapshot', 'click', () => $('#snapshot-dialog').close());
on('#start-camera', 'click', () => { window.location.href = '/live'; });
on('#stop-camera', 'click', () => {
  $('#camera-feedback').textContent = 'No camera stream runs in this overview card. Open Live View to start or stop the actual camera.';
  feedback('Use the Start Camera and Stop Camera controls on Live View.');
});
document.querySelectorAll('[data-refresh-records]').forEach(button => button.addEventListener('click', () => window.location.reload()));
on('#fullscreen-camera', 'click', async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if ($('.camera-stage').requestFullscreen) await $('.camera-stage').requestFullscreen();
    else { feedback('Fullscreen is unavailable in this browser. Use the browser fullscreen command instead.'); return; }
    feedback('Fullscreen changed. Press Escape to return to the dashboard.');
  } catch { feedback('Fullscreen was blocked by the browser. You can use the browser fullscreen command instead.'); }
});
function openUserForm(id = null) {
  editingUserId = id;
  const user = users.find(item => item.id === id);
  const fields = $('#user-form').elements;
  $('#user-form').reset();
  $('#user-error').textContent = '';
  $('#user-dialog-title').textContent = user ? 'Edit Demo User' : 'Add Demo User';
  if (user) { fields.username.value = user.username; fields.role.value = user.role; fields.status.value = user.status; }
  $('#user-dialog').showModal();
  fields.username.focus();
}
on('#add-user', 'click', () => openUserForm());
on('#user-rows', 'click', event => {
  const edit = event.target.closest('[data-edit-user]');
  const remove = event.target.closest('[data-delete-user]');
  if (edit) openUserForm(Number(edit.dataset.editUser));
  if (remove) {
    deletingUserId = Number(remove.dataset.deleteUser);
    $('#delete-description').textContent = `Remove ${users.find(user => user.id === deletingUserId).username} from this tab's demo records?`;
    $('#delete-dialog').showModal();
  }
});
on('#user-form', 'submit', event => {
  event.preventDefault();
  if (!event.currentTarget.reportValidity()) return;
  const fields = event.currentTarget.elements;
  const username = fields.username.value.trim();
  if (!username || users.some(user => user.id !== editingUserId && user.username.toLowerCase() === username.toLowerCase())) { $('#user-error').textContent = 'Enter a unique username. Another demo user already has this name.'; return; }
  const values = { username, role: fields.role.value, status: fields.status.value };
  if (editingUserId !== null) Object.assign(users.find(user => user.id === editingUserId), values);
  else users.push({ id: nextUserId++, ...values });
  renderUsers(); $('#user-dialog').close();
  $('#user-feedback').textContent = `${username} saved in demo memory only. No account or permissions were created.`;
});
on('#confirm-delete', 'click', () => {
  const user = users.find(item => item.id === deletingUserId);
  if (!user) return;
  users = users.filter(item => item.id !== deletingUserId);
  renderUsers(); $('#delete-dialog').close();
  $('#user-feedback').textContent = `${user.username} removed from demo records. Reload to restore the original sample users.`;
  deletingUserId = null;
});
document.querySelectorAll('[data-close]').forEach(button => button.addEventListener('click', () => document.getElementById(button.dataset.close).close()));
document.querySelectorAll('dialog').forEach(dialog => dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); }));
renderUsers();

function setServiceStatus(id, text, tone) {
  const node = $('#' + id + '-status');
  node.textContent = text;
  node.className = 'status-reading status-' + tone;
}

// Read actual service health; operational summaries are rendered from SQLite.
async function loadSystemStatus() {
  if (!$('#server-status')) return;
  const serviceIds = ['camera', 'ai', 'database', 'alerts'];
  const labels = { connected: 'Connected', waiting: 'Waiting', not_connected: 'Not Connected', not_started: 'Not Started', running: 'Online', ready: 'YOLOv8 Ready', active: 'YOLOv8 Active', error: 'YOLOv8 Error' };
  try {
    const response = await fetch('/api/status', {
      cache: 'no-store',
      signal: AbortSignal.timeout(5000)
    });
    if (!response.ok) throw new Error('Status request failed');
    const data = await response.json();
    if (data.system !== 'VisionGuard' || !labels[data.status] ||
        serviceIds.some(id => !Object.hasOwn(labels, data[id]))) {
      throw new Error('Unexpected status response');
    }
    setServiceStatus('server', 'Online', 'green');
    serviceIds.forEach(id => {
      const tone = data[id] === 'error' ? 'red' : ['running', 'connected', 'active'].includes(data[id]) ? 'green' : 'yellow';
      const text = id === 'database' && data[id] === 'error' ? 'Database Unavailable'
        : id === 'alerts' ? (data[id] === 'active' ? 'Internal Alerts Active' : data[id] === 'error' ? 'Alerts Unavailable' : labels[data[id]])
        : labels[data[id]];
      setServiceStatus(id, text, tone);
    });
  } catch {
    setServiceStatus('server', 'Offline / Unavailable', 'red');
    serviceIds.forEach(id => setServiceStatus(id, 'Unknown', 'red'));
  }
}
loadSystemStatus();
