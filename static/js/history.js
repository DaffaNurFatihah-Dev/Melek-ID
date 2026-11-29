const reportForm = $('#export-form'), detail = $('#export');
let sequence = 0;
async function preview() {
  const id = ++sequence;
  $('#pdf-columns').disabled = !reportForm.querySelector('[value=table]').checked;
  $('#download').disabled = true;
  if (!detail.open) return;
  if (!reportForm.checkValidity()) { $('#preview').textContent = 'Lengkapi rentang waktu laporan.'; return; }
  $('#preview').textContent = 'Menghitung pratinjau…';
  const query = new URLSearchParams(new FormData(reportForm));
  try {
    const d = await api('/api/report-preview?' + query);
    if (id !== sequence) return;
    $('#preview').textContent = [d.label, d.kind, d.total+' kejadian', 'Interval '+d.interval, d.sections.join(', ')].join(' · ');
    $('#download').disabled = false;
  } catch (err) { if (id === sequence) $('#preview').textContent = err.message; }
}
detail.addEventListener('toggle', preview);
reportForm.addEventListener('input', () => { ++sequence; $('#download').disabled = true; });
reportForm.addEventListener('change', preview);
reportForm.addEventListener('submit', e => { if ($('#download').disabled) e.preventDefault(); });
const clearDialog = $('#clear-dialog');
const confirmClear = $('#confirm-clear'), cancelClear = $('#cancel-clear');
$('#clear').addEventListener('click', () => {
  $('#clear-error').textContent = '';
  clearDialog.showModal();
});
cancelClear.addEventListener('click', () => clearDialog.close());
clearDialog.addEventListener('cancel', event => {
  if (confirmClear.disabled) event.preventDefault();
});
$('#clear-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (confirmClear.disabled) return;
  confirmClear.disabled = cancelClear.disabled = true;
  confirmClear.textContent = 'Menghapus…';
  $('#clear-error').textContent = '';
  try {
    await api('/api/events', 'DELETE');
    location.reload();
  } catch (error) {
    $('#clear-error').textContent = error.message;
    confirmClear.disabled = cancelClear.disabled = false;
    confirmClear.textContent = 'Hapus kejadian';
  }
});
