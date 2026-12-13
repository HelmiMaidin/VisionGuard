"use strict";
// Filter server-rendered SQLite rows. Demo data never populates these tables.
document.querySelectorAll('[data-stored-records]').forEach(panel => {
  const search = panel.querySelector('[data-record-search]');
  const filter = panel.querySelector('[data-record-filter]');
  const rows = [...panel.querySelectorAll('[data-record-kind]')];
  function update() {
    const query = search.value.trim().toLowerCase();
    let visible = 0;
    for (const row of rows) {
      row.hidden = (filter.value !== 'all' && !row.dataset.recordKind.split(',').map(value => value.trim()).includes(filter.value)) || !row.textContent.toLowerCase().includes(query);
      if (!row.hidden) visible++;
    }
    panel.querySelector('[data-record-empty]').hidden = visible > 0;
    panel.querySelector('[data-record-count]').textContent = `Showing ${visible} of ${rows.length} loaded SQLite records`;
    panel.dispatchEvent(new CustomEvent('stored-records-updated'));
  }
  search.addEventListener('input', update);
  filter.addEventListener('change', update);
  update();
});
