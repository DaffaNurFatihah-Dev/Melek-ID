# Panduan presentasi Melek id

Melek id mencatat indikasi visual berupa penutupan mata yang bertahan dan bukaan mulut yang menyerupai menguap. Dashboard memantau satu wajah, memberi alarm untuk indikasi kantuk, dan menyajikan riwayat yang bisa diperiksa per interval atau diekspor sebagai PDF. Gunakan istilah *indikasi visual* saat menjelaskan hasil.

[Dokumentasi teknis lengkap](dokumentasi-teknis.md) memuat peta tiap file dan detail implementasi untuk persiapan tanya jawab.

## File yang dibuka saat demo

1. [app.py](../app.py) menunjukkan halaman dan API yang menghubungkan tiap bagian.
2. [detector.py](../core/detector.py) mengambil frame dan menghitung EAR/MAR. [tracking.py](../core/tracking.py) memutuskan kapan episode dimulai, terkonfirmasi, dan selesai.
3. [database.py](../core/database.py) menyimpan sesi dan episode. [reports.py](../core/reports.py) mengolahnya menjadi interval yang dipakai grafik dan [laporan PDF](../core/report_pdf.py).
4. [serial_bridge.py](../esp32_alarm/serial_bridge.py) mengirim perintah ke [firmware buzzer](../esp32_alarm/src/main.cpp) ketika ingin menunjukkan simulasi ESP32.

## Alur program

```text
Webcam → OpenCV → landmark wajah dari MediaPipe → hitung EAR dan MAR
                                                      ↓
                                  Periksa ambang dan durasi kondisi
                                      ↓                          ↓
                          Status langsung dan alarm      Sesi dan episode ke SQLite
                                                                 ↓
                                              Filter periode dan kelompokkan interval
                                                                 ↓
                                                  Grafik, tabel, PDF, dan ringkasan AI
```

1. Saat tombol **Mulai pantau** ditekan, Flask memanggil `Detector.start()`. Webcam diproses di thread latar agar halaman dan API tetap bisa melayani permintaan ketika kamera aktif.
2. MediaPipe mencari titik wajah pada frame video. `measure()` di `core/detector.py` mengubah koordinat landmark menjadi piksel dan menghitung rasio mata serta mulut. Video hanya diproses di memori. [Dokumentasi MediaPipe Face Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker?tab=Python)
3. `Tracking.observe()` di `core/tracking.py` menerima waktu, EAR, dan MAR. Jika rasio melewati ambang, program mulai menghitung durasi. Jika kondisinya berhenti atau wajah hilang, timer kembali ke awal. Jika durasi minimum tercapai, program mencatat satu episode dan memperbarui episode yang sama selama kondisi berlangsung.
4. Browser membaca `/api/status` dan membunyikan alarm saat status `NGANTUK` aktif dan audio diizinkan. SQLite mencatat waktu awal, jenis, durasi, dan EAR terendah atau MAR tertinggi pada episode. Tabel `sessions` mencatat kapan kamera aktif, sedangkan `events` mencatat kejadiannya.
5. `core/reports.py` menyaring kejadian berdasarkan waktu mulai dan membaginya ke interval dalam WIB. Grafik, tabel, dan PDF mengambil hasil dari fungsi pengolahan yang sama. Fungsi laporan juga menghitung berapa lama kamera aktif di setiap interval, sehingga nol kejadian bisa dibedakan dari interval tanpa pemantauan.

## Rumus dan alasan ambang

- **EAR** per mata = `(d(p2,p6) + d(p3,p5)) / (2 × d(p1,p4))`. Pembilang memakai dua jarak antara kelopak. Penyebut memakai lebar mata. Program merata-ratakan EAR mata kiri dan kanan. Nilai berkurang ketika kelopak mendekat. [Soukupová dan Čech, Real-Time Eye Blink Detection using Facial Landmarks](https://cmp.felk.cvut.cz/ftp/articles/cech/Soukupova-CVWW-2016.pdf)
- **MAR** dalam implementasi ini = `jarak bibir atas–bawah / jarak sudut mulut kiri–kanan`. Rasio membesar saat mulut terbuka. Nilai ini juga bisa naik ketika seseorang berbicara atau sengaja membuka mulut.

| Kondisi pada kode | Durasi minimum | Hasil |
|---|---:|---|
| EAR di bawah 0,20 | 1,5 detik | Satu indikasi kantuk dan alarm browser |
| MAR di atas 0,60 | 1,0 detik | Satu indikasi menguap |

Jawaban untuk pertanyaan “Kenapa angkanya segitu?”

> Kami memakai nilai awal yang tetap agar perilaku prototipe bisa diuji. Makalah EAR menampilkan 0,20 sebagai contoh ambang pada grafik kedipan. Pada Melek id, EAR 0,20, MAR 0,60, dan kedua durasi adalah parameter prototipe. Syarat durasi menyaring perubahan singkat seperti kedipan. Hasil uji di webcam ini menunjukkan apakah nilai awal cocok untuk kondisi dan peserta yang kami coba.

Kalimat terakhir dipakai setelah pengujian benar-benar dilakukan. Nilai ekstrem pada riwayat merupakan nilai selama episode terkonfirmasi. Untuk kondisi normal atau kedipan yang tidak menghasilkan episode, amati angka di kartu status dan catat rentang pengamatan.

## Uji singkat sebelum presentasi

Ulangi setiap kondisi tiga kali per peserta, dengan persetujuan peserta. Catat jarak, pencahayaan, dan apakah peserta berkacamata. Gunakan inisial. Ukur jumlah percobaan yang sesuai harapan sebelum menyimpulkan apakah nilai ambang cukup untuk demo.

| Kondisi yang dicoba | Yang dicatat | Harapan |
|---|---|---|
| Tatap kamera dengan mata terbuka | Rentang EAR dan MAR | Status normal |
| Kedip seperti biasa | Apakah ada kejadian atau bunyi | Tidak tercatat |
| Pejamkan mata sekitar dua detik | EAR, durasi, kejadian dan bunyi | Satu indikasi kantuk |
| Ucapkan satu kalimat | MAR dan apakah tercatat | Idealnya tanpa indikasi menguap |
| Simulasikan menguap lebih dari satu detik | MAR, durasi, dan kejadian | Satu indikasi menguap |
| Keluar dari bingkai | Status dan apakah bunyi berhenti | Status tidak ada wajah |

Jika ambang salah memicu atau gagal menangkap kondisi, catat hasilnya. Sudut kamera, penerangan, bentuk wajah, dan ekspresi dapat mengubah hasil. Sampel beberapa anggota cukup untuk uji fungsi di kelas. Kesimpulan akurasi yang lebih luas membutuhkan data berlabel yang lebih banyak.

## Urutan demo

1. Buka Dashboard di `http://127.0.0.1:5000`, klik **Mulai pantau**, lalu pastikan suara browser dan speaker aktif. Tunjukkan landmark, nilai EAR/MAR, dan kedipan normal.
2. Pejamkan mata sekitar dua detik, buka mata, lalu simulasikan menguap. Setelah alarm dan status ditunjukkan, klik **Berhenti pantau** dan buka **Riwayat**.
3. Pilih **Atur filter**, lalu gunakan **Rentang khusus** yang mencakup kejadian. Pilih interval **Menit** dan buka **Detail interval**. Ubah interval ke **Jam** dan tunjukkan bahwa kejadian yang sama dikelompokkan berbeda. Jumlah total tetap sama selama rentang dan jenis kejadian sama.
4. Buka **Ekspor laporan**, pilih grafik dan tabel, cek pratinjau, unduh dan buka PDF. PDF memuat semua kejadian yang cocok dengan filter meski layar hanya menampilkan satu halaman tabel.
5. Jika ingin menunjukkan Gemini, buka **Analisis AI** dan pakai periode yang sama. Tunjukkan ringkasan lokal terlebih dahulu. Gemini menggunakan agregat laporan dan teks percakapan, sedangkan aturan EAR/MAR berjalan di laptop.

Jika kamera atau audio tersendat, jalankan `python demo.py` dari virtual environment lalu buka `http://127.0.0.1:5001/riwayat`. Sebutkan bahwa riwayat tersebut berasal dari sampel rasio sintetis. Lanjutkan demo dari filter grafik dan ekspor PDF atau buka [contoh laporan](contoh-laporan-sintetis.pdf).

## Pembagian penjelasan

- Penyaji pertama menjelaskan masalah, landmark, rumus, dan ambang sambil menunjukkan Dashboard.
- Penyaji kedua meneruskan dari penyimpanan SQLite ke grafik, PDF, dan peran Gemini. Keduanya perlu bisa menjelaskan hubungan antara satu episode, satu baris riwayat, dan satu batang grafik.
- Di laporan, isi pembagian pekerjaan berdasarkan kontribusi yang benar-benar dilakukan. Untuk membahas elektro, perlihatkan kiriman status serial ke ESP32, keluaran GPIO untuk buzzer dan LED, serta batas waktu saat pengiriman berhenti. Gunakan label simulasi saat menampilkan Wokwi. Lihat [langkah menjalankan modul ESP32](../README.md#alarm-esp32-di-wokwi).

## Pertanyaan yang mungkin muncul

| Pertanyaan | Jawaban singkat |
|---|---|
| Kenapa memakai rasio? | Pembagian dengan lebar membantu mengurangi pengaruh skala gambar. Perubahan sudut kepala masih bisa mengubah rasio. |
| Kenapa memakai waktu dan bukan jumlah frame? | Kecepatan webcam dan pemrosesan bisa berubah. Durasi diukur dari waktu sampel sehingga aturan 1,5 detik tetap bisa dijelaskan pada FPS yang berbeda. |
| Kalau mata tertutup selama tiga detik, berapa kali tercatat? | Satu kali. Episode diidentifikasi oleh sesi, waktu awal, dan jenisnya. Sampel berikutnya memperbarui durasi serta nilai ekstrem episode itu. |
| Apakah Gemini menentukan kapan alarm menyala? | Alarm mengikuti status dari aturan lokal. Gemini hanya merangkum agregat laporan dan menjawab pertanyaan pengguna. |
| Apa yang dikerjakan ESP32? | ESP32 menerima status serial, membunyikan piezo, dan menyalakan LED jika kondisi alarm terpenuhi. Firmware mematikan kedua keluaran setelah dua detik tanpa status. Wokwi menunjukkan respons rangkaian virtual. |
