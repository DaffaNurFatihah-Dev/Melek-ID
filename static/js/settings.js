const form = $('#settings');
function values() {
  const data = Object.fromEntries(new FormData(form));
  for (const box of form.querySelectorAll('[type=checkbox]')) data[box.name] = box.checked;
  for (const slider of form.querySelectorAll('[type=range]')) data[slider.name] = Number(slider.value);
  return data;
}
form.oninput = e => { if (e.target.type === 'range') e.target.nextElementSibling.value = e.target.value; };
form.onsubmit = async e => {
  e.preventDefault();
  try { await api('/api/settings','POST',values()); $('#saved').textContent = 'Pengaturan tersimpan.'; }
  catch { $('#saved').textContent = 'Pengaturan gagal disimpan.'; }
};
$('#test').onclick = () => playAlarm({...values(), alarm_file:$('#upload-msg').dataset.file},true);
$('#upload').onclick = async () => {
  const file = $('#file').files[0];
  if (!file) { $('#upload-msg').textContent = 'Pilih file suara terlebih dahulu.'; return; }
  const data = new FormData(); data.append('file',file);
  try {
    const response = await fetch('/api/alarm/upload',{method:'POST',body:data});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    $('#upload-msg').dataset.file = result.file;
    form.elements.alarm_sound.value = 'custom';
    $('#upload-msg').textContent = 'File aktif · '+result.file;
  } catch (err) { $('#upload-msg').textContent = err.message || 'Unggah gagal.'; }
};
