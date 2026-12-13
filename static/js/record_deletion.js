"use strict";

// Reuse one confirmation dialog for tables and the existing alert cards.
(() => {
  const dialog = document.querySelector('#record-delete-dialog');
  if (!dialog) return;
  const confirm = document.querySelector('#record-delete-confirm');
  const cancel = document.querySelector('#record-delete-cancel');
  const acknowledge = document.querySelector('#record-delete-confirmation');
  const errorText = document.querySelector('#record-delete-error');
  let pending = null;
  let saving = false;
  const controllers = [];

  function announceBusy(busy) {
    window.dispatchEvent(new CustomEvent('record-deletion-state', { detail: { busy } }));
  }
  function reset() {
    pending = null; saving = false; announceBusy(false);
    controllers.forEach(controller => controller.update());
  }
  dialog.addEventListener('close', reset);
  dialog.addEventListener('cancel', event => { if (saving) event.preventDefault(); });
  // The shared dashboard closes dialogs on backdrop click. Prevent that only
  // while a write is in progress; otherwise backdrop/Escape are ordinary Cancel.
  dialog.addEventListener('click', event => { if (saving && event.target === dialog) event.stopImmediatePropagation(); }, true);
  cancel.addEventListener('click', () => { if (!saving) dialog.close(); });
  acknowledge.addEventListener('change', () => { confirm.disabled = saving || (pending?.all && !acknowledge.checked); });

  function open(controller, all) {
    if (pending || saving) return;
    const ids = controller.selected();
    if (!all && !ids.length) { controller.feedback.textContent = 'No records selected.'; return; }
    pending = { controller, all, ids };
    announceBusy(true); // Freeze alert polling while a selection is confirmed.
    const collection = controller.panel.dataset.recordCollection;
    const label = collection === 'events' ? 'behaviour events' : collection;
    document.querySelector('#record-delete-title').textContent = all ? 'Delete ALL ' + label + '?' : 'Delete selected records?';
    document.querySelector('#record-delete-description').textContent = (all
      ? 'Are you sure you want to delete ALL stored ' + label + '? This includes records outside this list and any filters. This action cannot be undone.'
      : 'Permanently delete ' + ids.length + ' selected ' + label + '? This action cannot be undone.')
      + (collection === 'events' ? ' This removes the master incidents, linked alerts, exclusive linked detections and owned evidence. Shared and unrelated detections are kept.' : ' Only this collection is removed. Master incidents and evidence will be kept.');
    document.querySelector('#record-delete-all-check').hidden = !all;
    acknowledge.checked = false; confirm.disabled = all;
    confirm.textContent = all ? 'Delete All' : 'Delete'; cancel.disabled = false;
    errorText.textContent = '';
    controllers.forEach(item => item.update());
    dialog.showModal(); cancel.focus();
  }

  confirm.addEventListener('click', async () => {
    if (!pending || saving || (pending.all && !acknowledge.checked)) return;
    const task = pending;
    saving = true; confirm.disabled = true; cancel.disabled = true; acknowledge.disabled = true;
    confirm.textContent = 'Deleting…'; errorText.textContent = '';
    try {
      const response = await fetch(task.all ? task.controller.panel.dataset.deleteAllUrl : task.controller.panel.dataset.deleteUrl, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
        signal: AbortSignal.timeout(15000),
        body: JSON.stringify(task.all ? { confirmation: 'DELETE_ALL' } : { ids: task.ids, confirmation: 'DELETE_SELECTED' })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Deletion failed. No success was confirmed.');
      if (!Number.isSafeInteger(data.deleted)) throw new Error('Unexpected deletion response. Refresh to check stored records.');
      const message = data.deleted + ' records deleted.' + (data.linked_alerts_deleted ? ' ' + data.linked_alerts_deleted + ' linked alerts deleted.' : '')
        + (data.linked_detections_deleted ? ' ' + data.linked_detections_deleted + ' linked detections deleted.' : '');
      try { sessionStorage.setItem('visionguard-delete-result', message); } catch { /* Feedback is optional. */ }
      task.controller.feedback.textContent = message + ' Refreshing stored rows and counters…';
      // All these pages are server-rendered. Reload updates rows, summaries and
      // the alert cursor together, without changing or reopening the camera.
      window.location.reload();
    } catch (error) {
      errorText.textContent = error.message + ' If the connection failed, refresh before retrying to check whether deletion completed.';
      saving = false; confirm.disabled = task.all && !acknowledge.checked;
      confirm.textContent = task.all ? 'Delete All' : 'Delete'; cancel.disabled = false;
    } finally { acknowledge.disabled = false; }
  });

  document.querySelectorAll('[data-record-collection]').forEach(panel => {
    const top = panel.querySelector('[data-select-all]');
    const removeSelected = panel.querySelector('[data-delete-selected]');
    const removeAll = panel.querySelector('[data-delete-all]');
    const count = panel.querySelector('[data-selection-count]');
    const feedback = panel.querySelector('[data-delete-feedback]');
    if (!top || !removeSelected || !removeAll || !feedback) return;
    const checkboxes = () => [...panel.querySelectorAll('[data-record-select]')];
    const visible = checkbox => !checkbox.closest('tr, .alert-item')?.hidden;
    const controller = { panel, feedback,
      selected: () => checkboxes().filter(item => item.checked && visible(item)).map(item => Number(item.value)),
      update() {
        const boxes = checkboxes();
        for (const box of boxes) {
          if (!visible(box)) box.checked = false;
          box.disabled = !!pending;
        }
        const shown = boxes.filter(visible);
        const selected = shown.filter(item => item.checked).length;
        top.checked = shown.length > 0 && selected === shown.length;
        top.indeterminate = selected > 0 && selected < shown.length;
        top.disabled = !!pending || !shown.length;
        removeSelected.disabled = !!pending || !selected;
        removeAll.disabled = !!pending;
        count.textContent = selected + ' selected';
      }
    };
    controllers.push(controller);
    top.addEventListener('change', () => {
      for (const checkbox of checkboxes()) checkbox.checked = top.checked && visible(checkbox);
      controller.update();
    });
    panel.addEventListener('change', event => { if (event.target.matches('[data-record-select]')) controller.update(); });
    panel.addEventListener('stored-records-updated', () => controller.update());
    removeSelected.addEventListener('click', () => open(controller, false));
    removeAll.addEventListener('click', () => open(controller, true));
    controller.update();
    try {
      const result = sessionStorage.getItem('visionguard-delete-result');
      if (result) { feedback.textContent = result; sessionStorage.removeItem('visionguard-delete-result'); }
    } catch { /* Do not require storage for deletion. */ }
  });
})();
