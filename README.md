# Melek id

Aplikasi Flask lokal untuk memantau indikasi kantuk dan menguap pada satu wajah. Webcam default mengirim frame ke MediaPipe Face Landmarker. Dashboard menampilkan video dan alarm, sedangkan SQLite menyimpan sesi serta kejadian. Laporan lokal dan PDF tersedia tanpa layanan AI.

## Menjalankan di Windows 64-bit

Dari folder proyek, jika `.venv` dan `data/models/face_landmarker.task` sudah tersedia, jalankan di PowerShell:

```powershell
.\.venv\Scripts\python.exe app.py
```

Buka http://127.0.0.1:5000 dan klik **Mulai pantau**. Jalankan satu proses server untuk satu webcam dan satu database. Tombol **Berhenti pantau** mengakhiri sesi. Pindah halaman tetap memungkinkan pemantauan berjalan. Klik **Mulai pantau** juga menyiapkan audio browser. Saat berpindah halaman, browser dapat meminta interaksi lagi sebelum mengizinkan suara.

Panel webcam selalu berasio 16:9. Aplikasi meminta frame 1280 × 720 agar video memenuhi panel dengan proporsi asli dan seluruh frame terlihat. Jika kamera mengirim rasio lain, panel tetap menampilkan seluruh gambar dengan ruang di sisinya. Gunakan **Layar penuh** untuk memperbesar gambar dan `Esc` untuk kembali, jika browser mendukungnya.

### Pemasangan dari awal

Pasang Python 3.13 64-bit terlebih dahulu. Buat `.venv` baru setelah menyalin proyek ke komputer lain.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
if (!(Test-Path data\models\face_landmarker.task)) {
    New-Item -ItemType Directory -Force data\models | Out-Null
    $modelUrl = 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'
    Invoke-WebRequest -UseBasicParsing -Uri $modelUrl -OutFile data\models\face_landmarker.task
}
Get-FileHash data\models\face_landmarker.task -Algorithm SHA256
.\.venv\Scripts\python.exe app.py
```

SHA-256 model versi 1 adalah `64184E229B263107BC2B804C6625DB1341FF2BB731874B0BCC2FE6544E0BC9FF`. Pemantauan dan laporan berjalan lokal setelah pemasangan. Gemini dan Wokwi memerlukan internet. Font Plus Jakarta Sans disertakan dengan lisensi di `static/fonts/OFL.txt`.

Jalur deteksi memakai MediaPipe Tasks dalam mode VIDEO dengan satu wajah. Versi yang diperiksa pada Windows x64 dan Python 3.13.7 ialah MediaPipe 0.10.32, OpenCV contrib 4.12.0.88, NumPy 2.2.6 dan ReportLab 4.4.10. Paket OpenCV contrib menyediakan modul `cv2`. [Face Landmarker untuk Python](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python) · [MediaPipe](https://pypi.org/project/mediapipe/0.10.32/) · [OpenCV](https://pypi.org/project/opencv-contrib-python/4.12.0.88/) · [NumPy](https://pypi.org/project/numpy/2.2.6/) · [ReportLab](https://pypi.org/project/reportlab/4.4.10/)

## Struktur program untuk presentasi

Untuk menjelaskan alur, mulai dari `app.py`, lanjut ke kamera dan keputusan deteksi, lalu ke penyimpanan dan hasil. Buka modul ESP32 jika ingin mendemokan alarm serial.

| File | Tanggung jawab |
|---|---|
| `app.py` | Membuat aplikasi Flask dan menghubungkan halaman serta API ke modul di bawah. |
| `core/detector.py` | Membaca webcam, mengambil landmark MediaPipe, dan menghitung EAR/MAR. |
| `core/tracking.py` | Menentukan status dari ambang dan durasi serta mengelola episode. |
| `core/config.py` | Menyimpan nilai ambang dan membaca preferensi alarm. |
| `core/database.py` | Menyimpan sesi dan kejadian ke SQLite. |
| `core/reports.py` | Memfilter kejadian dan mengelompokkan data per interval WIB. |
| `core/report_pdf.py` | Menyusun grafik dan tabel laporan PDF. |
| `core/gemini.py` dan `core/analysis_jobs.py` | Meminta ringkasan Gemini dan mengelola permintaan di latar belakang. |
| `templates/` dan `static/` | Menampilkan video, status, pengaturan, grafik, dan tabel di browser. |
| `esp32_alarm/serial_bridge.py` → `esp32_alarm/src/main.cpp` | Meneruskan status Flask ke firmware yang menggerakkan buzzer dan LED. |

`demo.py` membuka riwayat sintetis untuk latihan. Buka [dokumentasi teknis lengkap](docs/dokumentasi-teknis.md) untuk diagram arsitektur, penjelasan tiap file, referensi API, penyimpanan, dan pengujian. Lihat juga [panduan presentasi](docs/presentasi.md) dan [contoh laporan PDF](docs/contoh-laporan-sintetis.pdf). `tests/` berisi verifikasi aplikasi, browser, dan bridge ESP32. Folder data lokal dan hasil build dibuat atau diisi saat setup.

Untuk menampilkan grafik dan PDF dengan riwayat sintetis, jalankan:

```powershell
.\.venv\Scripts\python.exe demo.py
```

Buka http://127.0.0.1:5001/riwayat. Riwayat demo memakai database sementara yang terpisah dari riwayat pribadi.

## Ambang dan alarm

Ubah konstanta berikut di `core/config.py`, lalu mulai ulang server.

| Parameter | Nilai awal | Arti |
|---|---:|---|
| `EAR_LIMIT` | 0,20 | Rasio bukaan mata harus di bawah nilai ini |
| `EYE_SECONDS` | 1,5 detik | Lama mata tertutup sebelum satu indikasi kantuk tercatat dan alarm aktif |
| `MAR_LIMIT` | 0,60 | Rasio bukaan mulut harus di atas nilai ini |
| `MOUTH_SECONDS` | 1,0 detik | Lama mulut terbuka sebelum satu kejadian menguap tercatat |

Status mata menutup dan mulut membuka muncul sejak awal pengamatan. Saat durasi minimum tercapai, aplikasi mencatat waktu awal episode, memperbarui durasi, dan menyimpan EAR terendah atau MAR tertinggi. Wajah yang hilang mereset kedua timer. Nilai terakhir yang masih memenuhi kondisi menentukan durasi akhir episode.

**Pengaturan** menyimpan nama, tampilan titik wajah, jenis suara, frekuensi, jeda dan volume alarm di `data/settings.json`. File lama dibaca menggunakan daftar preferensi yang didukung. Suara MP3, WAV, atau OGG yang diunggah tersimpan di `static/uploads`. Tombol **Tes alarm** mencoba pilihan suara sebelum disimpan.

## Waktu, cakupan, dan riwayat

- Sesi dimulai pada frame pertama yang berhasil diproses. Durasi kamera mencakup frame saat wajah tidak terlihat. Sesi selesai pada frame terakhir saat dihentikan atau kamera gagal. Jeda frame melebihi `FRAME_TIMEOUT` memisahkan sesi.
- SQLite mencatat kemajuan kira-kira setiap detik dan pada perubahan episode. Setelah proses terputus mendadak, sesi ditutup pada pengamatan terakhir yang telah tersimpan. Bagian akhir yang belum sempat ditulis bisa hilang.
- Waktu baru, grafik, tabel, dan PDF menggunakan WIB (UTC+7). Rentang memakai batas mulai inklusif dan selesai eksklusif. Periode 7/30 hari mencakup hari kalender ini. Kejadian masuk ke interval berdasarkan waktu mulainya. Durasi kamera dihitung dari irisan setiap sesi dengan interval.
- Di Dashboard dan Riwayat, grafik mengambil data terbaru setiap dua detik selama halaman terlihat. **Atur filter** mengubah periode, interval, dan jenis kejadian. Garis di bawah batang menandai cakupan kamera. Buka **Detail interval** atau klik batang untuk membaca angkanya.
- Tabel di bawah grafik menggunakan pagination server dengan 10, 25, 50, atau 100 baris per halaman. Saat kejadian baru masuk, tombol di atas tabel membuka data terbaru. Baris yang sedang dibaca tetap pada posisinya sampai pengguna memperbarui tabel atau berpindah halaman.
- Migrasi `data/melek.db` menambah tabel sesi dan kolom tanpa mengubah kejadian lama. Timestamp lokal versi lama diperlakukan sebagai WIB karena tidak menyimpan zona waktu. Jika komputer dahulu memakai zona lain, waktu aslinya tidak dapat dipastikan. Kolom yang belum pernah direkam ditampilkan sebagai **—**.
- Video dan foto wajah hanya diproses di memori. **Hapus semua kejadian** di Riwayat menghapus kejadian setelah konfirmasi dan tetap menyimpan durasi sesi.

## Laporan dan Analisis AI

Di **Riwayat**, terapkan filter lalu buka **Ekspor laporan**. Panel menyalin filter yang diterapkan dan dapat diubah secara terpisah. Pilih isi laporan dan kolom tabel, periksa jumlah hasil di pratinjau, lalu unduh PDF A4. Seluruh hasil yang cocok disertakan jika tabel dipilih, termasuk saat layar sedang membuka halaman berikutnya. Jika grafik melebihi 480 interval, perbesar interval atau persempit rentang waktu. Di **Analisis AI**, pilih tanggal dan jam mulai serta selesai dalam WIB. Rentang awal mencakup sekitar 24 jam terakhir.

Untuk mengaktifkan Gemini, buat `.env` bila belum ada:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Isi `GEMINI_API_KEY` dan, bila perlu, `GEMINI_MODEL`, lalu mulai ulang server. Analisis dan chat mengirim agregat periode yang diterapkan beserta pertanyaan pengguna. Kunci dibaca di backend. Ringkasan berbasis data tetap ditampilkan saat Gemini belum tersedia.

Chat dan hasil analisis terakhir disimpan di browser yang dipakai. Permintaan yang sedang berjalan diteruskan oleh server saat pindah halaman. Buka lagi **Analisis AI** untuk melihat status atau hasilnya. Ringkasan AI menampilkan periode yang dipakai saat diminta. Tombol **Hapus chat** mengosongkan percakapan lokal. Hasil yang belum diambil tersedia selama server aktif, hingga satu jam setelah selesai.

## Alarm ESP32 di Wokwi

Folder [esp32_alarm](esp32_alarm/) berisi firmware dan rangkaian simulasi. Melek id tetap menjalankan deteksi di laptop. Bridge membaca `/api/status` dan mengirim perintah teks ke ESP32 melalui serial virtual pada port lokal 4000. Yang dikirim hanya status alarm.

1. Buka folder `esp32_alarm` sebagai folder terpisah di VS Code. Pasang **PlatformIO IDE** (`platformio.platformio-ide`) dan **Wokwi Simulator** (`wokwi.wokwi-vscode`). Tekan tombol **Build** PlatformIO, atau jalankan `pio run` di terminal PlatformIO. [Panduan build Wokwi](https://docs.wokwi.com/vscode/platformio)
2. Tekan `F1`, lalu pilih **Wokwi: Start Simulator**. Jika diminta aktivasi, pilih **Wokwi: Request a new License** dan ikuti langkah di browser. Biarkan tab simulator terlihat supaya serial virtual tetap berjalan. [Aktivasi Wokwi](https://docs.wokwi.com/vscode/getting-started) · [Serial virtual](https://docs.wokwi.com/vscode/project-config#serial-port-forwarding)
3. Di terminal folder utama `melek-id`, pasang dependensi bridge sekali, lalu jalankan bridge. Server Flask perlu berjalan untuk memakai status kamera.

```powershell
.\.venv\Scripts\python.exe -m pip install -r esp32_alarm/requirements.txt
.\.venv\Scripts\python.exe esp32_alarm/serial_bridge.py
```

Saat status menjadi **Indikasi kantuk** dan alarm aktif dengan volume di atas nol, ESP32 membunyikan piezo di GPIO25 dan menyalakan LED di GPIO26 melalui resistor 220 Ω. Nada firmware 1.600 Hz. LED mengikuti interval bunyi. Saat kamera kembali normal, alarm dimatikan, atau koneksi ke Flask gagal, buzzer berhenti. Jika bridge berhenti mengirim, ESP32 mematikan buzzer sendiri setelah dua detik tanpa perintah.

Untuk demo tanpa webcam, jalankan `.\.venv\Scripts\python.exe esp32_alarm/serial_bridge.py --demo`. Simulator bergantian menerima `IDLE`, `ALARM`, dan `OFFLINE`. Hentikan bridge dengan `Ctrl+C` saat berbunyi untuk memperlihatkan batas waktu firmware. Simulasi ini menguji logika alarm dan komunikasi serial.

## Verifikasi

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
```

Uji browser opsional bisa memakai Google Chrome atau Microsoft Edge:

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m tests.browser_check
# Gunakan Edge jika Chrome belum terpasang:
.\.venv\Scripts\python.exe -m tests.browser_check --browser msedge
```

Tes memakai direktori dan SQLite sementara, stream kamera sintetis, serta respons Gemini simulasi. Uji browser memeriksa Dashboard, Riwayat, ekspor, dan alarm pada koneksi putus. Untuk memeriksa perangkat fisik, mulai sesi di laptop, coba kedipan singkat dan penutupan mata lebih dari 1,5 detik, lalu buka mata. Coba menguap dan keluar dari bingkai. Periksa waktu, durasi dan nilai di Riwayat, serta dengarkan alarm lewat speaker laptop.
