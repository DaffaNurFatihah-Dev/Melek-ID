# Dokumentasi teknis Melek id

Melek id memantau indikasi kantuk dan menguap pada satu wajah melalui webcam. Dashboard menampilkan kamera dan nilai bukaan mata serta mulut. Aplikasi membunyikan alarm untuk indikasi kantuk dan mencatat episode ke SQLite agar pengguna bisa memeriksa tren berdasarkan waktu serta membuat laporan PDF. Analisis AI menambahkan ringkasan dari Gemini. Modul ESP32 memperagakan alarm perangkat melalui buzzer dan LED di Wokwi.

## Daftar isi

- [Arsitektur sistem](#arsitektur-sistem)
- [Instalasi dan cara menjalankan](#instalasi-dan-cara-menjalankan)
- [Peta file dan folder](#peta-file-dan-folder)
- [Kamera dan aturan deteksi](#kamera-dan-aturan-deteksi)
- [Penyimpanan dan siklus sesi](#penyimpanan-dan-siklus-sesi)
- [Grafik riwayat dan laporan PDF](#grafik-riwayat-dan-laporan-pdf)
- [Pengaturan suara dan alarm browser](#pengaturan-suara-dan-alarm-browser)
- [Analisis Gemini dan riwayat chat](#analisis-gemini-dan-riwayat-chat)
- [Serial ESP32 dan rangkaian Wokwi](#serial-esp32-dan-rangkaian-wokwi)
- [Referensi HTTP](#referensi-http)
- [Verifikasi dan pemecahan masalah](#verifikasi-dan-pemecahan-masalah)
- [Urutan penjelasan saat presentasi](#urutan-penjelasan-saat-presentasi)

## Arsitektur sistem

Buka [diagram sistem yang bisa diedit di draw.io](alur-sistem-melek-id.drawio) untuk melihat alur utama, deteksi kamera, sesi dan SQLite, laporan, Gemini, serta alarm ESP32.

```text
Webcam default
  │ frame
  ▼
OpenCV ──► MediaPipe Face Landmarker ──► EAR dan MAR ──► Tracking
  │                                                       │
  │ JPEG dengan titik opsional                            ├─► Sesi dan episode ──► SQLite
  ▼                                                       │                            │
/video_feed ──► Panel kamera di browser                   ▼                            ▼
                                                     /api/status                   reports.py
                                                          │                            │
                                            ┌─────────────┴────────────┐               ├─► Grafik dan tabel
                                            ▼                          ▼               ├─► PDF A4
                                        Alarm browser             Bridge serial        └─► Agregat untuk Gemini
                                                                       │
                                                                       ▼
                                                                 ESP32 di Wokwi
                                                                 GPIO25 dan GPIO26
```

[`app.py`](../app.py) merakit aplikasi dengan `create_app()`. Fungsi ini memuat pengaturan, membuka penyimpanan, membuat objek detektor serta pengelola permintaan AI, dan mendaftarkan halaman serta API. Flask merender HTML awal lewat Jinja. JavaScript lalu mengambil pembaruan status, grafik, dan tabel. Detektor dan permintaan Gemini berjalan di thread latar masing-masing. Stream video dapat dibuka dan ditutup oleh browser saat navigasi, sementara detektor berjalan sampai dihentikan atau terjadi gangguan.

## Instalasi dan cara menjalankan

### Aplikasi utama di Windows

Jalankan dari folder yang berisi `app.py`. Jika `.venv` dan file model sudah ada, gunakan perintah pertama di bawah. Untuk komputer baru, ikuti [pemasangan Python, dependensi, dan model](../README.md#pemasangan-dari-awal). Buat virtual environment baru di komputer tujuan karena `.venv` merujuk interpreter serta jalur lokal.

```powershell
.\.venv\Scripts\python.exe app.py
```

Buka `http://127.0.0.1:5000`. Klik **Mulai pantau** untuk membuka webcam default dan **Berhenti pantau** untuk mengakhiri sesi. Hentikan proses dengan `Ctrl+C` di terminal. Gunakan satu proses Flask per webcam dan satu folder data. Jalur ini memakai Python 3.13 x64, dependensi dari `requirements.txt`, dan model `data/models/face_landmarker.task`. Setelah pemasangan, deteksi, alarm browser, grafik, dan ekspor PDF berjalan secara lokal.

### Riwayat sintetis untuk demo

```powershell
.\.venv\Scripts\python.exe demo.py
```

Buka `http://127.0.0.1:5001/riwayat`. Fungsi `seed_demo()` memasukkan sampel EAR/MAR sintetis per detik untuk tiga sesi, masing-masing sekitar satu menit. Sampel melewati `Tracking.observe()` yang dipakai detektor kamera. Demo membuat database dan folder unggahan sementara yang dibersihkan saat proses selesai. Label data sebagai sintetis ketika dipakai dalam presentasi.

### Fitur opsional

| Fitur | Yang diperlukan |
|---|---|
| Gemini | Internet, `GEMINI_API_KEY` di `.env`, dan model Gemini yang tersedia untuk key tersebut. |
| ESP32 Wokwi | PlatformIO IDE dan Wokwi Simulator di VS Code, firmware yang sudah dibangun, PySerial untuk bridge, serta akses ke Wokwi. |
| Verifikasi | `requirements-dev.txt` untuk rangkaian tes. Playwright dan Chrome atau Edge diperlukan untuk tes browser. |

## Peta file dan folder

| Lokasi | Yang ada di dalamnya |
|---|---|
| Root proyek | Titik masuk aplikasi dan demo, daftar dependensi, serta pengaturan repositori. |
| `core/` | Kamera, aturan deteksi, pengaturan, SQLite, laporan, PDF, dan Gemini. |
| `templates/` | Halaman lengkap dan potongan HTML Jinja yang dipakai ulang. |
| `static/` | CSS, JavaScript, ikon, font, dan file suara unggahan. |
| `data/` | Database, preferensi aplikasi, dan model wajah lokal. |
| `esp32_alarm/` | Firmware Arduino untuk ESP32, konfigurasi PlatformIO, rangkaian Wokwi, serta program bridge. |
| `tests/` | Uji Python dan pemeriksaan perilaku di browser. |
| `docs/` | Dokumentasi, panduan presentasi, dan PDF contoh. Subfolder `referensi/` menyimpan pedoman mata kuliah lokal. |
| `.vscode/` | Preferensi tampilan file di VS Code untuk workspace. |
| `.venv/` | Interpreter virtual environment, skrip, dan paket terpasang untuk komputer ini. |
| `.git/` | Metadata dan riwayat perubahan Git. |

### Root dan konfigurasi editor

| File | Fungsi |
|---|---|
| [`README.md`](../README.md) | Panduan setup, cara menjalankan, ringkasan struktur, dan tautan dokumentasi. |
| [`app.py`](../app.py) | Titik masuk server Flask di `127.0.0.1:5000`. `create_app(data_dir, upload_dir)` memungkinkan tes dan demo memakai data terpisah. |
| [`demo.py`](../demo.py) | Menjalankan aplikasi pada port 5001 dengan riwayat sintetis. |
| [`requirements.txt`](../requirements.txt) | Flask untuk HTTP, Requests untuk Gemini, python-dotenv untuk konfigurasi, NumPy dan OpenCV contrib untuk frame, MediaPipe untuk landmark, serta ReportLab untuk PDF. |
| [`requirements-dev.txt`](../requirements-dev.txt) | Memuat dependensi aplikasi dan menambahkan pypdf untuk memeriksa hasil laporan. |
| [`.env.example`](../.env.example) | Contoh nama variabel `GEMINI_API_KEY` dan `GEMINI_MODEL`. |
| `.env` | Konfigurasi Gemini pada komputer lokal. Simpan key di file ini dan bagikan contoh `.env.example` saat memindahkan source. |
| [`.gitignore`](../.gitignore) | Mengabaikan key, data pribadi, unggahan, environment Python, cache, hasil build, dan PDF pedoman mata kuliah. |
| [`.vscode/settings.json`](../.vscode/settings.json) | Menyembunyikan cache Python, `.venv`, hasil PlatformIO, serta `demo-output` dari Explorer VS Code. |

### Modul Python di core

| File | Tanggung jawab dan titik masuk |
|---|---|
| [`core/__init__.py`](../core/__init__.py) | Menandai `core` sebagai paket Python yang bisa diimpor oleh aplikasi dan tes. |
| [`core/config.py`](../core/config.py) | Menyediakan jalur data dan model, ambang deteksi, nilai pengaturan default, sanitasi nilai, dan simpan JSON lewat penggantian file sementara. |
| [`core/detector.py`](../core/detector.py) | `open_model()` membuka Face Landmarker. `ear()` dan `measure()` menghitung rasio. `Detector` mengelola thread, kamera, JPEG terakhir, dan status. |
| [`core/tracking.py`](../core/tracking.py) | `Episode` mencatat awal, durasi, dan nilai ekstrem. `Tracking.observe()` menentukan status dan memicu pencatatan SQLite. |
| [`core/database.py`](../core/database.py) | `Store` menyiapkan tabel serta indeks, bermigrasi dari database versi lama, dan menyediakan operasi `start()`, `checkpoint()`, dan `clear_events()`. |
| [`core/reports.py`](../core/reports.py) | `bounds()` menentukan waktu WIB. `report()` menghitung interval, kejadian, cakupan, dan halaman tabel. `selection()` memvalidasi isi ekspor. |
| [`core/report_pdf.py`](../core/report_pdf.py) | `build()` merender judul, ringkasan, grafik vektor, tabel, dan footer ke buffer PDF di memori. |
| [`core/gemini.py`](../core/gemini.py) | `ask()` membentuk agregat, mengirim prompt dan percakapan ke Gemini, lalu mengembalikan teks atau pesan gagal. |
| [`core/analysis_jobs.py`](../core/analysis_jobs.py) | `AIJobs` menerima permintaan dengan ID, menjalankan thread, dan menyimpan hasil sementara. |

### Halaman dan komponen Jinja

| File | Fungsi |
|---|---|
| [`templates/base.html`](../templates/base.html) | Kerangka semua halaman, sidebar dan navigasi, impor stylesheet, dan tempat memasang skrip per halaman. |
| [`templates/dashboard.html`](../templates/dashboard.html) | Tombol mulai/berhenti, panel 16:9 dan layar penuh, status kamera, nilai EAR/MAR, durasi sesi, serta tren dan tabel. |
| [`templates/riwayat.html`](../templates/riwayat.html) | Tren dan daftar kejadian, dialog konfirmasi hapus semua, serta formulir ekspor. |
| [`templates/analisis.html`](../templates/analisis.html) | Formulir rentang khusus WIB, ringkasan lokal, hasil analisis, dan percakapan Gemini. |
| [`templates/pengaturan.html`](../templates/pengaturan.html) | Formulir nama pengguna, overlay landmark, suara, volume, jeda, unggah audio, dan tes alarm. |
| [`templates/_monitoring.html`](../templates/_monitoring.html) | Menggabungkan filter, grafik, dan tabel yang dipakai Dashboard serta Riwayat. |
| [`templates/_filters.html`](../templates/_filters.html) | Macro untuk merender field periode, tanggal/jam, interval, dan jenis kejadian sesuai kebutuhan halaman. |
| [`templates/_trend.html`](../templates/_trend.html) | Batang tiap interval, penanda cakupan kamera, dan pembaca detail jumlah kejadian. |
| [`templates/_event_table.html`](../templates/_event_table.html) | Baris kejadian, pilihan jumlah per halaman, dan navigasi pagination. |
| [`templates/_counts.html`](../templates/_counts.html) | Ringkasan jumlah kejadian dan waktu kamera aktif untuk hari ini dan sesi aktif. |

### Frontend dan aset

| File | Fungsi |
|---|---|
| [`static/style.css`](../static/style.css) | Warna, font, panel glass, sidebar yang mengikuti scroll dan bisa diciutkan, animasi, layout responsif, serta tampilan kamera, grafik, tabel, dan dialog. |
| [`static/js/common.js`](../static/js/common.js) | Pembungkus `fetch` JSON, preferensi sidebar, pengaturan tanggal, interaksi interval, polling status, dan mesin alarm browser. |
| [`static/js/dashboard.js`](../static/js/dashboard.js) | Mengirim perintah kamera, memperbarui angka dan status, memasang stream baru saat sesi berubah, serta mengatur fullscreen. |
| [`static/js/trend.js`](../static/js/trend.js) | Memuat grafik secara berkala, menjaga pilihan interval, menangani filter dan pagination, serta menyalin filter ke panel ekspor. |
| [`static/js/history.js`](../static/js/history.js) | Memperbarui pratinjau PDF dan mengelola konfirmasi hapus semua kejadian. |
| [`static/js/settings.js`](../static/js/settings.js) | Mengubah form ke payload JSON, menyimpan preferensi, mengunggah file, dan menjalankan tes alarm. |
| [`static/js/analysis.js`](../static/js/analysis.js) | Menampilkan chat, membuat ID job, menyimpan progres dan hasil ke `localStorage`, serta mengambil status job setelah halaman dibuka lagi. |
| [`static/icons/navigation.svg`](../static/icons/navigation.svg) | Kumpulan simbol SVG navigasi. |
| [`static/icons/LICENSE.txt`](../static/icons/LICENSE.txt) | Lisensi ISC untuk ikon Lucide yang dipakai. |
| [`static/fonts/PlusJakartaSans.ttf`](../static/fonts/PlusJakartaSans.ttf) | Font Plus Jakarta Sans yang dimuat secara lokal. |
| [`static/fonts/OFL.txt`](../static/fonts/OFL.txt) | SIL Open Font License untuk font tersebut. |
| `static/uploads/.gitkeep` | Menjaga folder unggahan tetap ada dalam Git ketika kosong. |
| `static/uploads/alarm.wav` | Suara yang sekarang ada di folder unggahan lokal. Format unggah lain disimpan sebagai `alarm.mp3` atau `alarm.ogg`. |

### Firmware dan simulasi

| File atau folder | Fungsi |
|---|---|
| [`esp32_alarm/platformio.ini`](../esp32_alarm/platformio.ini) | Environment `esp32dev`, platform `espressif32 @ 6.12.0`, framework Arduino, dan kecepatan serial 115200. |
| [`esp32_alarm/src/main.cpp`](../esp32_alarm/src/main.cpp) | Parser pesan serial, state alarm, timeout koneksi, nada buzzer, dan keluaran LED. |
| [`esp32_alarm/diagram.json`](../esp32_alarm/diagram.json) | Komponen dan sambungan rangkaian virtual Wokwi. |
| [`esp32_alarm/wokwi.toml`](../esp32_alarm/wokwi.toml) | Lokasi firmware BIN/ELF dan port virtual RFC2217. |
| [`esp32_alarm/serial_bridge.py`](../esp32_alarm/serial_bridge.py) | Membaca status Flask, memetakannya ke tiga perintah serial, dan menyambung ulang setelah port putus. |
| [`esp32_alarm/requirements.txt`](../esp32_alarm/requirements.txt) | Menambahkan PySerial 3.5. Requests sudah terpasang dari dependensi aplikasi utama. |
| `esp32_alarm/.pio/` | Hasil build dan cache PlatformIO. Wokwi membaca `firmware.bin` serta `firmware.elf` dari `.pio/build/esp32dev/`. Build ulang dengan `pio run` jika folder ini kosong. |

### Data, dokumentasi, dan tes

| File atau folder | Fungsi |
|---|---|
| `data/melek.db` | Database SQLite lokal yang menyimpan sesi dan kejadian. |
| `data/melek.db-wal` dan `data/melek.db-shm` | File pendamping SQLite WAL yang dapat muncul selama database aktif. Jika perlu menyalin database untuk dipindah, hentikan server secara normal dan pastikan koneksi sudah ditutup. |
| `data/settings.json` | Pengaturan yang tersimpan. Jika file belum ada, aplikasi memakai default sampai pengguna menyimpan preferensi. |
| `data/models/face_landmarker.task` | Aset model MediaPipe untuk menemukan landmark satu wajah. |
| [`docs/dokumentasi-teknis.md`](dokumentasi-teknis.md) | Peta implementasi, diagram alur, kontrak API, dan panduan verifikasi ini. |
| [`docs/presentasi.md`](presentasi.md) | Urutan penjelasan, alasan memilih ambang awal, daftar uji, dan contoh jawaban saat tanya jawab. |
| [`docs/contoh-laporan-sintetis.pdf`](contoh-laporan-sintetis.pdf) | Contoh laporan yang bisa dibuka tanpa menjalankan aplikasi. |
| `docs/referensi/Panduan Project Mata Kuliah Pemrograman Dasar.pdf` | Salinan lokal pedoman tugas mata kuliah. Git mengabaikan file ini. |
| [`tests/__init__.py`](../tests/__init__.py) | Menandai paket tes agar pemeriksaan browser dapat dijalankan dengan `python -m tests.browser_check`. |
| [`tests/test_app.py`](../tests/test_app.py) | Tes tracking, data lama, webcam simulasi, API, pengaturan, filter, paginasi, PDF, dan agregat AI. |
| [`tests/test_esp32.py`](../tests/test_esp32.py) | Tes pemetaan status alarm, koneksi gagal, dan urutan demo bridge. |
| [`tests/browser_check.py`](../tests/browser_check.py) | Skenario Edge/Chrome melalui Playwright. Menguji layout, panel kamera, sidebar, grafik, PDF, penghapusan, dan alarm dengan data sintetis. |
| `__pycache__/` | Cache bytecode Python yang dapat muncul di folder modul setelah program dijalankan. |

## Kamera dan aturan deteksi

### Mengapa frame memenuhi panel 16:9

1. `Detector._loop()` membuka webcam indeks `0` dengan OpenCV dan meminta lebar 1280 serta tinggi 720 piksel. Hasilnya bergantung pada perangkat dan driver. Jika permintaan mode ini membuat pembacaan pertama gagal, detektor membuka ulang webcam dengan mode bawaan. [Referensi OpenCV VideoCapture](https://docs.opencv.org/4.7.0/d8/dfe/classcv_1_1VideoCapture.html)
2. Detektor mencerminkan frame secara horizontal agar gerakan konsisten dengan pratinjau cermin. OpenCV mengubah BGR ke RGB untuk MediaPipe dalam mode VIDEO. Program memakai deteksi dari satu wajah dan bisa memberi titik landmark di frame asli setelah pengukuran.
3. Detektor mengemas gambar menjadi JPEG. Browser membaca stream MJPEG di `/video_feed`. CSS menetapkan panel `aspect-ratio: 16 / 9` dan gambar `object-fit: contain`. Karena 1280 ÷ 720 sama dengan 16 ÷ 9, frame tersebut mengisi seluruh panel dan setiap tepinya terlihat. Pada resolusi lain, `contain` mempertahankan proporsi dan dapat menyisakan ruang di sisi atas/bawah atau kiri/kanan.
4. Mode **Layar penuh** membuat panel mengikuti layar. Pada layar dengan rasio lain, ruang kosong menjaga seluruh frame tetap terlihat. Pengaturan ukuran di browser tidak memengaruhi piksel yang dipakai menghitung EAR/MAR.

### Pengukuran EAR dan MAR

MediaPipe menghasilkan koordinat landmark ternormalisasi. `measure()` mengalikan koordinat `x` dengan lebar frame dan `y` dengan tinggi frame. Kedua sumbu lalu dinyatakan dalam piksel sehingga jarak Euclidean memakai skala yang sama. Landmarks yang dipakai tercantum pada `MATA_KANAN`, `MATA_KIRI`, dan `MULUT`.

| Rasio | Rumus yang dipakai | Cara membaca |
|---|---|---|
| EAR, *Eye Aspect Ratio* | Per mata, `(d(p2,p6) + d(p3,p5)) / (2 × d(p1,p4))`. Aplikasi merata-ratakan dua mata. | Dua jarak antarkelopak pada pembilang mengecil ketika mata menutup. |
| MAR, *Mouth Aspect Ratio* | `d(bibir atas, bibir bawah) / d(sudut kiri, sudut kanan)`. | Jarak vertikal relatif membesar ketika mulut terbuka. |

Contoh sederhana. Jika lebar mata 40 px dan dua jarak kelopak masing-masing 6 px, EAR satu mata adalah `(6 + 6) / (2 × 40) = 0,15`. Jika mulut selebar 50 px dengan jarak antar bibir 35 px, MAR adalah `35 / 50 = 0,70`. Angka ini bisa memenuhi syarat rasio, kemudian `Tracking` tetap memeriksa durasinya. Referensi rumus EAR dan cara menjelaskan ambang ada di [panduan presentasi](presentasi.md#rumus-dan-alasan-ambang).

| Konstanta di `core/config.py` | Nilai | Efek |
|---|---:|---|
| `EAR_LIMIT` | 0,20 | Sampel mata memenuhi kondisi saat EAR lebih kecil dari ambang. |
| `EYE_SECONDS` | 1,5 detik | Minimum durasi kondisi mata untuk membuat indikasi kantuk. |
| `MAR_LIMIT` | 0,60 | Sampel mulut memenuhi kondisi saat MAR lebih besar dari ambang. |
| `MOUTH_SECONDS` | 1,0 detik | Minimum durasi kondisi mulut untuk mencatat menguap. |
| `FRAME_TIMEOUT` | 3 detik | Jeda antar frame yang melebihi angka ini memisahkan sesi. |

Durasi memakai selisih waktu monotonic, sehingga jumlah frame yang sempat diproses boleh berbeda. Timer mata dan mulut berjalan sendiri. Jika sampel sudah terkonfirmasi lalu rasio kembali normal, episode diselesaikan pada sampel terakhir yang masih memenuhi kondisi. Wajah hilang mereset kedua timer. Jika keduanya terkonfirmasi pada waktu yang sama, keduanya bisa tercatat, dengan `NGANTUK` sebagai status yang ditampilkan.

```text
Rasio melewati ambang ─► Catat waktu mulai ─► Kondisi bertahan hingga durasi minimum
                                                      │
                                                      ▼
Rasio pulih atau wajah hilang ◄─ Perbarui episode ◄─ Episode terkonfirmasi
             │
             ▼
        Reset timer
```

| Status API | Kapan muncul |
|---|---|
| `NONAKTIF` | Kamera berhenti atau gagal. Pesan kegagalan tersedia pada field `error`. |
| `MEMULAI` | Thread sedang membuka model dan webcam. |
| `MENUNGGU_FRAME` | Pemantauan aktif, tetapi jeda frame telah menutup sesi sebelumnya. |
| `TIDAK_ADA_WAJAH` | Frame terproses, tetapi rasio wajah yang dapat dipakai belum tersedia. |
| `NORMAL` | Wajah terukur dan rasio ada dalam batas normal. |
| `MENUTUP` atau `MEMBUKA` | Rasio mata atau mulut melewati ambang, durasi minimum belum tercapai. |
| `NGANTUK` atau `MENGUAP` | Rasio dan durasi untuk episode terkait sudah terpenuhi. |

Ambang merupakan nilai awal prototipe. Pencahayaan, sudut kepala, wajah tertutup, ekspresi, serta perbedaan antar pengguna memengaruhi hasil. Berbicara atau sengaja membuka mulut bisa memicu MAR. Sebut hasil sebagai indikasi visual dan gunakan uji berlabel sebelum membuat klaim akurasi.

## Penyimpanan dan siklus sesi

```text
sessions.id  1 ───────── banyak  events.session_id

sessions                        events
 ├─ id                           ├─ id
 ├─ started                      ├─ session_id
 ├─ last_seen                    ├─ ts, tipe, detail
 └─ ended                        └─ duration, value
```

| Tabel | Kolom | Arti |
|---|---|---|
| `sessions` | `id` | ID sesi dan primary key. |
| `sessions` | `started`, `last_seen`, `ended` | Waktu frame pertama, frame terakhir yang tersimpan, dan waktu tutup. `ended` kosong selama sesi masih aktif. |
| `events` | `id`, `session_id` | ID baris dan referensi ke sesi. Baris versi lama bisa memiliki `session_id` kosong. |
| `events` | `ts`, `tipe`, `detail` | Waktu mulai episode, jenis `NGANTUK` atau `MENGUAP`, serta keterangan aturan yang memicu. |
| `events` | `duration`, `value` | Durasi episode dalam detik dan nilai ekstremnya. Kantuk menyimpan EAR minimum, menguap menyimpan MAR maksimum. |

Frame pertama yang terproses memulai sesi. Durasi monitoring mencakup waktu ketika kamera mengirim frame walaupun wajah sedang keluar dari bingkai. Checkpoint kira-kira setiap detik, serta saat status konfirmasi episode berubah, memperbarui waktu sesi dan episode yang memenuhi syarat. Indeks unik `(session_id, ts, tipe)` membuat episode yang terus berlangsung diperbarui di baris yang sama.

Ketika proses berhenti atau kamera putus, sesi ditutup pada sampel terakhir. Ketika proses sebelumnya terputus mendadak, `Store` menutup sesi yang belum selesai menggunakan `last_seen` yang sudah tersimpan. Saat membuka database versi lama, kode menambah kolom yang belum ada. Waktu lama tanpa zona dibaca sebagai WIB. Kolom lama yang kosong ditampilkan sebagai tanda pisah. Frame dan foto wajah hanya ada di memori selama pemrosesan dan penayangan.

## Grafik riwayat dan laporan PDF

1. Dashboard default memakai **Hari ini**. Riwayat default memakai **7 hari terakhir**. Periode kalender mencakup hari berjalan. **Sesi aktif** menggunakan sesi yang dirujuk status detektor, sedangkan **Rentang khusus** meminta tanggal dan jam mulai serta selesai.
2. Rentang dalam WIB memakai aturan `mulai ≤ waktu mulai kejadian < selesai`. Misalnya pada rentang `08:00–09:00`, episode dengan awal `08:59:59` ikut dihitung, sedangkan awal `09:00:00` masuk rentang berikutnya.
3. Grafik membagi rentang per menit, jam, atau hari. Interval otomatis memakai menit hingga dua jam, jam hingga dua hari, dan hari untuk rentang lebih panjang. Backend membatasi satu laporan ke 480 interval.
4. Cakupan kamera dihitung dari irisan durasi sesi dengan setiap interval. Satu batang dapat memiliki nol kejadian dengan kamera aktif. Penanda cakupan membedakannya dari interval yang belum pernah dipantau.
5. Grafik menerima pembaruan sekitar dua detik ketika halaman terlihat. Tabel menampilkan data terbaru lebih dulu dan mendukung 10, 25, 50, atau 100 baris. Tombol pemuatan data baru memungkinkan pembaca tetap berada pada halaman tabel yang sedang dibaca.

Panel **Ekspor laporan** mengambil filter yang sedang diterapkan dan mengizinkan pengguna menyesuaikannya untuk PDF. Bagian yang tersedia mencakup ringkasan statistik, catatan periode, grafik, dan tabel. Pratinjau menampilkan periode dan jumlah baris sesuai filter. Jika tabel dipilih, PDF mencakup semua baris hasil filter. PDF A4 menandai zona WIB, menomori halaman, dan mengulang header tabel jika tabel melewati satu halaman. Catatan periode menggunakan agregat lokal. [Contoh PDF sintetis](contoh-laporan-sintetis.pdf)

Tombol **Hapus semua kejadian** membuka dialog konfirmasi di Riwayat. Setelah dikonfirmasi, operasi menghapus semua baris kejadian dari semua periode. Baris sesi tetap tersedia untuk perhitungan cakupan. API mengembalikan `409` jika pemantauan masih aktif.

## Pengaturan suara dan alarm browser

| Pengaturan | Default | Nilai yang diterima |
|---|---|---|
| `nama_pekerja` | `Pekerja` | Teks hingga 80 karakter setelah spasi tepi dihapus. |
| `tampil_titik` | Aktif | Boolean untuk overlay landmark. |
| `alarm_enabled` | Aktif | Boolean untuk izin alarm aplikasi. |
| `alarm_sound` | `beep` | `beep`, `sirine`, `pulse`, atau `custom`. |
| `alarm_freq` | 1200 Hz | 400–2000 Hz untuk nada Web Audio. |
| `alarm_volume` | 70 | 0–100 persen. |
| `alarm_interval_ms` | 1200 ms | 500–3000 ms sebagai jarak minimum mulai bunyi berikutnya. |
| `alarm_file` | Kosong | Nama audio yang dihasilkan oleh unggahan MP3, WAV, atau OGG. |

`common.js` membaca status sekitar setiap 450 ms setelah respons selesai. Alarm mengikuti status `NGANTUK` ketika pemantauan dan alarm aktif. Klik **Mulai pantau** memberi interaksi yang dibutuhkan browser untuk membuka audio. Setelah navigasi, kebijakan browser atau izin situs bisa meminta interaksi baru. **Tes alarm** mencoba suara memakai nilai formulir yang sedang dipilih. Unggahan menetapkan file kustom. Penyimpanan form menetapkan preferensi lainnya. Jika status pulih atau koneksi gagal, browser menghentikan suara pemantauan.

## Analisis Gemini dan riwayat chat

Ringkasan periode menghitung total, durasi kamera, dan interval puncak dari `reports.py`. Halaman memakai **Rentang khusus** dalam WIB, dengan isi awal sekitar 24 jam terakhir. Untuk meminta analisis, terapkan periode yang diinginkan, klik tombol analisis, atau kirim pesan pada chat.

```text
Browser ── POST dengan ID job dan filter ──► Flask membuat snapshot agregat
Browser ◄─ pending ─────────────────────────┤
                                            └─► Thread meminta jawaban Gemini
Browser ── GET status job ───────────────────────────┐
Browser ◄─ pending atau hasil ────────────────────────┘
   │
   └─ Simpan pesan, hasil, dan progres di localStorage
```

- Gemini menerima periode, jumlah berdasarkan jenis, durasi, informasi cakupan, dan interval yang tercatat, beserta teks pertanyaan dan konteks percakapan. Kamera, landmark, serta baris detail riwayat tetap berada di laptop. API key dibaca backend dari environment. `.env.example` mencantumkan model bawaan kode.
- Server menerima paling banyak empat job aktif. Penyimpanan memori dibatasi 64 job, dan hasil yang selesai kedaluwarsa setelah satu jam atau bisa dikeluarkan lebih awal ketika kapasitas penuh. Job memiliki ID 32 karakter heksadesimal sehingga pengiriman ulang ID yang sama mengambil status job tersebut.
- Browser menyimpan job ringkasan pada `melek.ai.insight.v1` dan percakapan pada `melek.ai.chat.v1`. Membuka halaman lagi melanjutkan pengambilan status untuk pekerjaan yang tersimpan. `melek.nav.compact` menyimpan pilihan ukuran sidebar. Data lokal browser mengikuti alamat dan port yang dipakai, sedangkan hasil tertunda di server hilang jika proses direstart.
- **Hapus chat** mengosongkan percakapan lokal. Jika key belum terisi, kuota habis, atau Gemini gagal menjawab, ringkasan lokal masih dapat dibaca. Alarm terus mengikuti aturan EAR/MAR di laptop.

## Serial ESP32 dan rangkaian Wokwi

```text
Flask /api/status
       │ HTTP JSON
       ▼
serial_bridge.py  ── ALARM / IDLE / OFFLINE + newline ──► ESP32
                              RFC2217 port 4000                ├─ GPIO25 → piezo → GND
                                                               └─ GPIO26 → 220 Ω → LED → GND
```

Bridge membaca JSON status setiap sekitar 0,35 detik ditambah waktu request dan mengirim satu baris ASCII. Tiga baris berikut membentuk protokol yang harus dipahami bridge dan firmware.

| Pesan | Kondisi | Keluaran |
|---|---|---|
| `ALARM` | Pemantauan aktif, status `NGANTUK`, alarm diizinkan, dan volume pengaturan di atas nol. | Nada 1.600 Hz, menyala 250 ms setiap periode 900 ms. LED mengikuti bunyi. |
| `IDLE` | Status aplikasi berhasil dibaca dan alarm sedang tidak diperlukan. | Buzzer dan LED mati. |
| `OFFLINE` | Pembacaan Flask gagal atau payload status tidak dapat dipakai. | Buzzer dan LED mati. |

Firmware menerima pesan yang diakhiri newline pada 115200 baud. Jika dua detik berlalu tanpa `ALARM` atau `IDLE` yang sah, mode menjadi `OFFLINE`. `millis()` mengatur pulsa sehingga loop tetap bisa membaca serial di sela bunyi. GPIO25 menghasilkan nada untuk piezo. GPIO26 menyalakan LED melewati resistor 220 Ω, dengan anoda LED di sisi resistor dan katoda ke GND. Pilihan jenis nada, frekuensi, dan jeda dari web berlaku untuk browser. Firmware menggunakan konstanta sendiri.

Untuk menjalankan, buka folder `esp32_alarm` di VS Code, build dengan `pio run` dari terminal PlatformIO, lalu pilih **Wokwi: Start Simulator**. Dari terminal root proyek, pasang dependensi bridge lalu jalankan perintah untuk integrasi langsung atau demo sintetis.

```powershell
.\.venv\Scripts\python.exe -m pip install -r esp32_alarm/requirements.txt
.\.venv\Scripts\python.exe esp32_alarm/serial_bridge.py
```

Tambahkan `--demo` pada perintah bridge untuk siklus IDLE 4 detik, ALARM 4 detik, dan OFFLINE 3 detik. Opsi `--app` mengubah alamat dasar Flask. Opsi `--port` mengubah port serial dari `rfc2217://127.0.0.1:4000`, misalnya ke port USB ketika ada perangkat fisik yang telah dikonfigurasi. [Langkah Wokwi dan persyaratan aktivasi](../README.md#alarm-esp32-di-wokwi)

## Referensi HTTP

### Halaman dan stream

| Metode dan jalur | Hasil |
|---|---|
| `GET /` | Dashboard dengan webcam, status, ringkasan, grafik, dan tabel. |
| `GET /riwayat` | Tren, tabel kejadian, dialog penghapusan, dan ekspor. |
| `GET /analisis` | Ringkasan periode khusus dan percakapan AI. |
| `GET /pengaturan` | Formulir preferensi dan audio. |
| `GET /video_feed` | Stream MJPEG `multipart/x-mixed-replace` dengan boundary `frame`. |
| `GET /alarm/<name>` | File suara dari direktori unggahan. |
| `GET /laporan.pdf` | Mengunduh PDF dengan filter serta pilihan bagian dan kolom. |
| `GET /static/<path>` | Aset lokal melalui route static Flask. |

### Endpoint JSON dan unggah

| Metode dan jalur | Masukan atau hasil |
|---|---|
| `GET /api/status` | `running`, `status`, `error`, `session`, `durasi`, `ear`, `mar`, `eye_seconds`, `mouth_seconds`, serta objek `alarm`. Durasi dalam detik. Rasio dapat bernilai `null`. |
| `POST /api/start` | Memulai thread webcam. `409` jika thread lama masih menutup sesi. Baca status berikutnya untuk hasil pembukaan kamera. |
| `POST /api/stop` | Menghentikan pemantauan dan menyelesaikan sesi. |
| `GET /api/stats` | `view=dashboard` atau `view=riwayat` dan filter. Mengembalikan fragmen HTML `trend`, ringkasan jumlah, serta `cards` untuk Dashboard. `table=1` ikut meminta fragmen tabel dan nomor halaman. |
| `GET /api/events` | Laporan JSON dengan agregat, interval, baris, dan metadata pagination. |
| `DELETE /api/events` | Menghapus semua kejadian saat pemantauan berhenti. `409` saat kamera masih berjalan. |
| `GET /api/report-preview` | Ringkasan ekspor berupa periode, jenis, jumlah, bagian terpilih, dan interval. |
| `GET /api/settings` | Membaca preferensi yang sedang berlaku. |
| `POST /api/settings` | Menerima objek JSON preferensi. `alarm_file` ditetapkan melalui unggahan. |
| `POST /api/alarm/upload` | Menerima multipart dengan field `file`, menyimpan ekstensi yang diizinkan, dan mengaktifkan tipe `custom`. |
| `POST /api/ai/insight` | Meminta ringkasan dengan filter laporan dan `job_id` opsional di JSON. |
| `POST /api/ai/chat` | Meminta jawaban dengan filter laporan dan JSON `messages` berisi objek `{role, text}`. Peran yang diterima adalah `user` dan `model`. |
| `GET /api/ai/jobs/<job_id>` | Mengembalikan `{pending: true}` atau hasil `{pending: false, ok, text}`. Job yang hilang menghasilkan `404`. |

Endpoint AI bisa menjawab langsung saat tidak menerima `job_id`. Saat menerima job baru, API menjawab `202` dengan status sedang diproses. Payload atau filter tidak valid menghasilkan `400`, sedangkan job baru saat slot penuh menghasilkan `429`.

### Query laporan

| Parameter | Nilai |
|---|---|
| `period` | `active`, `today`, `7d`, `30d`, atau `custom`. |
| `start` dan `end` | Tanggal dan jam WIB tanpa offset untuk `custom`, misalnya `2026-11-29T08:00`. |
| `interval` | `auto`, `minute`, `hour`, atau `day`. |
| `tipe` | Kosong untuk semua atau pilih `NGANTUK` atau `MENGUAP`. |
| `page` dan `size` | Halaman mulai dari 1 dan ukuran 10, 25, 50, atau 100 baris untuk tabel. |
| `section` | `summary`, `insight`, `chart`, `table`. Kirim parameter berulang untuk pilihan ganda di ekspor. |
| `column` | `ts`, `session_id`, `tipe`, `duration`, `value`, `detail`. Kirim parameter berulang jika tabel PDF dipilih. |

```powershell
# Lihat keadaan webcam serta pengaturan alarm
Invoke-RestMethod 'http://127.0.0.1:5000/api/status'

# Lihat statistik per jam dan halaman pertama kejadian pada hari ini
Invoke-RestMethod 'http://127.0.0.1:5000/api/events?period=today&interval=hour&page=1&size=10'
```

## Verifikasi dan pemecahan masalah

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -B -m tests.browser_check --browser msedge
```

Tes membuat database sementara. Tes unit memakai input rasio buatan, memeriksa migrasi, batas waktu, pemulihan webcam, ekspor multi-halaman, dan respons AI tiruan. Tes browser memeriksa halaman dengan ukuran desktop dan ponsel, penyesuaian panel kamera 16:9, layar penuh, tabel, dan suara. Pemeriksaan ESP32 di Python menguji keputusan bridge. Untuk mendengar buzzer simulasi, jalankan Wokwi dan bridge secara bersamaan.

| Gejala | Pemeriksaan |
|---|---|
| Perintah Python atau impor gagal | Jalankan dari root proyek, periksa `.venv/Scripts/python.exe`, lalu ikuti setup pada README. |
| Pesan model wajah belum tersedia | Unduh model dan periksa jalur serta SHA-256 pada langkah pemasangan README. |
| Webcam gagal dibuka | Tutup aplikasi lain yang sedang memakai webcam, periksa izin akses kamera desktop Windows, lalu mulai ulang pemantauan. |
| Area kosong di panel kamera | Periksa rasio frame yang dikirim webcam. Frame 16:9 memenuhi panel. Kamera dengan mode lain tetap menampilkan seluruh frame. |
| Tidak terdengar alarm | Coba **Tes alarm**, cek izin audio atau mute tab, nilai volume, dan status `NGANTUK`. Mengecek dengan kedipan singkat biasanya belum memenuhi 1,5 detik. |
| Grafik terlalu banyak titik | Ganti interval ke jam atau hari, atau persempit rentang agar jumlah interval tidak melebihi 480. |
| Riwayat kosong | Periksa periode WIB dan jenis filter. Lihat penanda cakupan untuk mengetahui apakah kamera aktif dalam periode tersebut. |
| Gemini terus gagal | Cek key, koneksi, model, dan kuota. Untuk job lama sesudah restart, kirim ulang permintaan. |
| Bridge menunggu serial | Build firmware di folder PlatformIO, periksa apakah simulator sedang aktif dan `wokwi.toml` memakai port 4000. |
| Port 5000 sedang dipakai | Periksa apakah proses Flask lama masih berjalan. Gunakan aplikasi yang sudah aktif atau hentikan proses dari terminalnya sebelum menjalankan lagi. |

## Urutan penjelasan saat presentasi

1. Buka [`app.py`](../app.py) dan tunjukkan route `/api/start`, `/api/status`, serta `/video_feed`. Peragakan bagaimana browser mulai menerima gambar dan angka.
2. Buka [`core/detector.py`](../core/detector.py) di bagian `measure()` untuk menjelaskan landmark, EAR/MAR, dan konversi ke piksel. Lanjut ke [`core/tracking.py`](../core/tracking.py) untuk menunjukkan syarat rasio, waktu, dan pembentukan satu episode.
3. Di [`core/database.py`](../core/database.py), tunjukkan relasi sesi dan kejadian. Gunakan satu episode contoh untuk menjelaskan waktu mulai, durasi, nilai ekstrem, dan letaknya di grafik. Ubah interval grafik tanpa mengubah rentang untuk memperlihatkan cara pengelompokan.
4. Tunjukkan bagaimana [`core/reports.py`](../core/reports.py) menyediakan data yang sama untuk grafik, PDF, dan ringkasan AI. Peragakan ekspor dengan pilihan kolom. Di Analisis AI, pindah halaman saat job berjalan lalu buka kembali.
5. Buka [`esp32_alarm/serial_bridge.py`](../esp32_alarm/serial_bridge.py) dan [`esp32_alarm/src/main.cpp`](../esp32_alarm/src/main.cpp). Tunjukkan aliran status, pulsa digital, keluaran buzzer dan LED, serta respons saat bridge dihentikan. Sebutkan penggunaan rangkaian virtual Wokwi dalam demo.

Gunakan [panduan presentasi](presentasi.md) untuk latihan pertanyaan ambang, urutan demo cadangan, dan pembagian penjelasan.
