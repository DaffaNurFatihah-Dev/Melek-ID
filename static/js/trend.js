const trend = $('#trend');
const eventTable = $('#event-table');
const filterForm = $('#history-filter');
const view = $('[data-monitor-view]').dataset.monitorView;
const liveState = $('#live-state');
let lastTrend = '', lastCards = '';
let revision = 0, loadingTable = false, polling = false;
let displayedSearch = location.search;

function setLive(connected) {
  const label = connected ? 'Langsung' : 'Pembaruan tertunda';
  if (liveState.textContent !== label) liveState.textContent = label;
  liveState.dataset.connected = String(connected);
}

function drawTrend(html) {
  if (lastTrend === html) return;
  const next = document.createElement('template');
  next.innerHTML = html;
  const oldBins = trend.querySelector('[data-bins]');
  const newBins = next.content.querySelector('[data-bins]');
  if (oldBins && newBins) {
    // Pertahankan fokus, posisi geser, dan interval yang sedang dibaca.
    for (const selector of ['.trend-period', '.y-scale', '.chart-scroll', '.chart-insight']) {
      const oldPart = trend.querySelector(selector);
      const newPart = next.content.querySelector(selector);
      if (oldPart.innerHTML !== newPart.innerHTML) oldPart.replaceChildren(...newPart.childNodes);
    }
    const selected = oldBins.value;
    const preferred = newBins.value;
    const sameRange = oldBins.length === newBins.length &&
      oldBins.options[0].value === newBins.options[0].value &&
      oldBins.options[oldBins.length-1].value === newBins.options[newBins.length-1].value;
    if (sameRange) {
      for (let i = 0; i < oldBins.length; i++) {
        oldBins.options[i].dataset.description = newBins.options[i].dataset.description;
        if (oldBins.options[i].text !== newBins.options[i].text) {
          oldBins.options[i].text = newBins.options[i].text;
        }
      }
    } else {
      oldBins.replaceChildren(...newBins.options);
    }
    oldBins.value = oldBins.dataset.picked ? selected : preferred;
    if (oldBins.selectedIndex < 0) oldBins.value = preferred;
    readBin(oldBins);
    const note = next.content.querySelector('.hint');
    const oldNote = trend.querySelector('.hint');
    if (note && !oldNote) trend.append(note);
    else if (note) oldNote.textContent = note.textContent;
    else oldNote?.remove();
  } else {
    trend.replaceChildren(next.content);
    const bins = trend.querySelector('[data-bins]');
    if (bins) readBin(bins);
  }
  lastTrend = html;
}

function summary(payload) {
  drawTrend(payload.trend);
  if (payload.cards && payload.cards !== lastCards) {
    $('#counts').innerHTML = payload.cards;
    lastCards = payload.cards;
  }
  setLive(true);
}

function statsURL(url, table) {
  const query = new URLSearchParams(url.search);
  query.set('view', view);
  if (table) query.set('table', '1');
  else {
    query.delete('table');
    query.delete('page');
    query.delete('size');
  }
  return '/api/stats?' + query;
}

async function refreshTrend() {
  if (document.hidden || polling || loadingTable) return;
  polling = true;
  const requestRevision = revision;
  try {
    const data = await api(statsURL(new URL(location.href), false));
    if (requestRevision !== revision) return;
    summary(data);
    const info = eventTable.querySelector('[data-total]');
    const button = $('#new-events');
    const delta = info ? data.total - Number(info.dataset.total) : 0;
    const changedPeriod = info && info.dataset.start !== data.start;
    button.hidden = data.total == null || (info && !delta && !changedPeriod);
    button.textContent = delta > 0 && (!changedPeriod || !Number(info.dataset.total))
      ? 'Lihat ' + delta + ' kejadian baru' : 'Perbarui tabel';
  } catch {
    if (requestRevision === revision) setLive(false);
  } finally { polling = false; }
}

const tableWidth = new ResizeObserver(() => {
  const scroller = eventTable.querySelector('.table-scroll');
  if (scroller) $('#scroll-hint').hidden = scroller.scrollWidth <= scroller.clientWidth;
});
function observeTable() {
  tableWidth.disconnect();
  const scroller = eventTable.querySelector('.table-scroll');
  if (scroller) {
    tableWidth.observe(scroller);
    tableWidth.observe(scroller.querySelector('table'));
  }
}
observeTable();

function copyExportFilters(url) {
  const form = $('#export-form');
  if (!form) return;
  for (const name of ['period','interval','tipe','start','end']) {
    const value = url.searchParams.get(name);
    if (value !== null) form.elements[name].value = value;
  }
  syncDates(form);
  form.dispatchEvent(new Event('change'));
}

async function loadTable(url, applyingFilters = false) {
  const id = ++revision;
  loadingTable = true;
  eventTable.setAttribute('aria-busy', 'true');
  const errorBox = $(applyingFilters ? '#filter-error' : '#table-error');
  errorBox.textContent = '';
  try {
    const data = await api(statsURL(url, true));
    if (id !== revision) return;
    const focused = document.activeElement;
    const wasPaging = focused.closest('.pager')?.contains(focused);
    const pageDirection = focused.getAttribute('rel');
    const wasSizing = focused.matches('.page-size select');
    if (url.searchParams.has('page')) url.searchParams.set('page', data.page);
    if (url.href !== location.href) history.pushState(null, '', url);
    displayedSearch = location.search;
    eventTable.innerHTML = data.table;
    observeTable();
    summary(data);
    $('#new-events').hidden = true;
    $('#table-error').textContent = '';
    const size = eventTable.querySelector('[name=size]');
    if (size) filterForm.elements.size.value = size.value;
    if (applyingFilters) {
      filterForm.closest('details').open = false;
      filterForm.closest('details').querySelector('summary').focus({preventScroll:true});
      copyExportFilters(url);
    } else if (wasSizing) {
      size?.focus({preventScroll:true});
    } else if (wasPaging) {
      const link = eventTable.querySelector('.pager [rel=' + pageDirection + ']') || eventTable.querySelector('.pager a');
      link?.focus({preventScroll:true});
      $('#kejadian').scrollIntoView({block:'start'});
    }
  } catch (err) {
    if (id === revision) {
      errorBox.textContent = err.message;
      const size = eventTable.querySelector('.page-size select');
      if (size) size.value = eventTable.querySelector('.table-tools').dataset.size;
    }
  } finally {
    if (id === revision) {
      loadingTable = false;
      eventTable.removeAttribute('aria-busy');
    }
  }
}

filterForm.addEventListener('submit', e => {
  e.preventDefault();
  const url = new URL(filterForm.action);
  url.search = new URLSearchParams(new FormData(filterForm));
  loadTable(url, true);
});
eventTable.addEventListener('click', e => {
  const link = e.target.closest('.pager a');
  if (!link || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button !== 0) return;
  e.preventDefault();
  loadTable(new URL(link.href));
});
eventTable.addEventListener('change', e => {
  if (!e.target.matches('.page-size select')) return;
  const url = new URL(location.href);
  url.searchParams.set('size', e.target.value);
  url.searchParams.delete('page');
  loadTable(url);
});
$('#new-events').onclick = () => {
  const url = new URL(location.href);
  url.searchParams.delete('page');
  loadTable(url);
};
window.addEventListener('popstate', () => {
  if (location.search !== displayedSearch) location.reload();
});
document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshTrend(); });
refreshTrend();
setInterval(refreshTrend, 2000);
