# Ujian Akhir Semester (UAS) — Sesi 3: Implementasi Edge AI Klasifikasi Gambar & Pengamanan Gateway

**Waktu Pengerjaan:** 1 Hari (Perorangan)  
**Target Pengumpulan:** Link Repository GitHub + Laporan Teknis (PDF)

---

## 1. Latar Belakang & Tugas

Kamu diminta membangun layanan **Klasifikasi Gambar berbasis Edge AI** berstandar produksi yang terbuka bagi pengguna publik namun terlindungi penuh dari penyalahgunaan trafik (*spam request*) maupun akses ilegal ke arsip prediksi:

- **NVIDIA Jetson AGX Xavier (`aarch64`)** di laboratorium berperan sebagai **Edge AI Server** yang menjalankan model klasifikasi gambar (**MobileNetV2 ONNX**) untuk memprediksi kelas objek (Top-3 prediksi + *confidence* + waktu inferensi `ms`) serta menyimpan arsip riwayat prediksi secara persisten.
- **Microsoft Azure VPS (`x86_64`)** berperan sebagai **Dashboard & Security Gateway Publik** berprotokol **HTTPS** yang membatasi laju permintaan (*rate limiting*), mengunci halaman arsip riwayat menggunakan autentikasi web, dan meneruskan permintaan inferensi ke Jetson lewat VPN privat.

Repository *starter* ini hanya berisi kode aplikasi mentah dan model AI-nya—tanpa `Dockerfile`, `docker-compose.yml`, konfigurasi Nginx, maupun `.env`. Baca dulu kode aplikasinya untuk mengetahui port, *endpoint*, dan variabel lingkungan yang dibutuhkan, lalu bangun seluruh infrastrukturnya dari nol.

### Struktur Folder Starter

```text
├── edge-ai/
│   ├── app.py
│   ├── classifier.py
│   ├── requirements.txt
│   └── models/
│       ├── download_model.py
│       ├── mobilenetv2-12.onnx
│       └── imagenet_classes.txt
└── dashboard/
    ├── app.py
    ├── requirements.txt
    └── templates/
        ├── index.html
        └── archive.html
```

---

## 2. Target Infrastruktur yang Wajib Dicapai

1. **Inisialisasi Bersih Jetson dari Nol (Tanpa Flashing) & Manajemen Memori Cloud:**
   - Tanpa melakukan *flashing* ulang OS, akses unit Jetson secara *headless* melalui akun lab dasar, lalu lakukan **pembersihan awal (*clean-slate reset*)** dari sisa sesi sebelumnya: hentikan & hapus seluruh *container*/volume Docker lama, reset aturan UFW ke kondisi awal, dan pastikan VPN Tailscale sebelumnya sudah *logout*. Setelah bersih, buat akun pengguna baru **`uas-NIM`** (masukkan ke grup `sudo` dan `docker`), lalu kerjakan seluruh konfigurasi berikutnya menggunakan akun **`uas-NIM`** tersebut.
   - Pada VM Azure (1 GiB RAM), buat dan aktifkan **Linux Swap minimal 2 GB secara permanen** (`/etc/fstab`) agar tetap aktif setelah *reboot*.

2. **Keamanan Berlapis (*Zero-Trust*, HTTPS, Rate Limit, & Basic Auth):**
   - Matikan login SSH memakai *password* serta matikan login `root` di kedua server (hanya autentikasi *SSH Key* yang boleh diterima; pada Jetson gunakan file konfigurasi *drop-in* seperti `/etc/ssh/sshd_config.d/99-uas.conf` agar mudah dipulihkan di akhir sesi).
   - Amankan domain publik Azure (`uas-nim.<region>.cloudapp.azure.com`) menggunakan **HTTPS (`443/tcp`)** dengan sertifikat SSL *self-signed*, serta alihkan seluruh akses `http://` (port `80`) secara otomatis (`301 Redirect`) ke `https://`.
   - *Firewall* di Azure (NSG & OS) hanya boleh membuka port SSH, HTTP, dan HTTPS.
   - *Firewall* di **Jetson** wajib menerapkan aturan ketat per-IP: trafik HTTP ke Jetson **hanya boleh diizinkan masuk dari alamat IP VPN milik VM Azure saja** (akses HTTP dari perangkat lain di VPN yang sama harus ditolak!). Port aplikasi *backend* di kedua server wajib tertutup rapat dari luar.
   - Pada Nginx di Azure, terapkan **Rate Limiting** (maksimal 2 permintaan/detik per IP, kelebihan wajib ditolak dengan status **`429`**) serta kunci halaman arsip riwayat klasifikasi menggunakan *HTTP Basic Auth* sementara halaman utama upload tetap terbuka untuk publik.

3. **Standar Produksi Container & Persistensi Arsip:**
   - Semua *container* dibangun dari satu repository GitHub hasil *fork* milikmu. Di dalam `Dockerfile`, aplikasi Python wajib dijalankan menggunakan *production server* dan berjalan sebagai **user non-root** di dalam *container*.
   - Pasang konfigurasi *healthcheck* pada *container*, pastikan arsip riwayat klasifikasi di Jetson tersimpan secara persisten, tambahkan *header* publik **`X-UAS-Student: Nama Lengkap - NIM`**, serta pastikan server sanggup menerima unggahan foto minimal **5 MB**.
   - Seluruh layanan wajib pulih otomatis saat proses dimatikan paksa maupun setelah perangkat di-*reboot*. File `.env`, file kredensial *Basic Auth*, sertifikat SSL, dan arsip lokal dilarang keras masuk ke GitHub.

4. **Penghematan Sumber Daya & Pemulihan Unit Lab di Akhir Sesi:**
   - Setelah seluruh pengujian dan pengambilan bukti selesai: hentikan VM Azure hingga berstatus *deallocated*; sedangkan pada Jetson, hentikan *container* Docker milikmu, hapus file *drop-in* *hardening* SSH (`/etc/ssh/sshd_config.d/99-uas.conf`) lalu *reload* layanan `ssh`, reset UFW agar akses SSH LAN akun lab dasar kembali terbuka untuk sesi berikutnya, serta *logout* VPN Tailscale.

---

## 3. Pengujian & Bukti yang Harus Disajikan di Laporan

Sajikan bukti (*screenshot* beserta analisis teknisnya) untuk seluruh skenario berikut:

1. **Setup Bersih Jetson (`uas-NIM`), Swap Cloud, & SSH Hardening:** Bukti pembersihan awal Jetson (Docker, UFW, dan Tailscale bersih) serta pembuatan/penggunaan akun `uas-NIM` (`id uas-NIM` & `whoami`), bukti Swap 2 GB aktif permanen di Azure (`free -h` & `/etc/fstab`), bukti *container* berjalan sebagai *user non-root*, serta bukti login SSH memakai *password* ditolak di kedua server.
2. **HTTPS Redirect & Klasifikasi Gambar Publik (> 2 MB):** Bukti `http://` otomatis dialihkan ke `https://` beserta *header* `X-UAS-Student`, lalu unggah foto **> 2 MB** dari HP (kuota seluler, tanpa VPN) hingga tampil Top-3 prediksi klasifikasi gambar dari Jetson (`aarch64`, kernel `tegra`) dan waktu inferensinya (`ms`).
3. **Uji Rate Limit (`429`), Basic Auth (`401`→`200`), & Zero-Trust Firewall:**
   - Kirim 15 permintaan cepat beruntun ke `https://uas-nim...` dan buktikan permintaan berlebih langsung diblokir dengan **`429`**.
   - Buktikan halaman arsip riwayat menolak akses tanpa login (`401`) dan berhasil terbuka dengan kredensial yang benar (`200`).
   - Buktikan akses HTTP ke IP VPN Jetson dari **Azure berhasil**, tetapi dari **laptop kamu langsung ditolak *firewall* Jetson**, serta port *backend* tertutup di kedua server.
4. **Uji Ketahanan (*Crash* & *Reboot*):** Matikan paksa proses aplikasi di Jetson lalu lanjutkan dengan *reboot* unit Jetson—buktikan *container* kembali `healthy` otomatis **dan arsip riwayat klasifikasi sebelumnya tetap utuh**.
5. **Eksperimen Performa AI & Mode Daya:** Bandingkan waktu inferensi (`ms`), jumlah *core* CPU aktif, suhu, dan daya Jetson pada mode daya bawaan vs mode performa penuh.
6. **Penutupan & Reset Lab:** Bukti Azure VM berstatus *deallocated*, serta pada Jetson bukti VPN sudah di-*logout* dan akses SSH dasar / UFW telah direset untuk sesi berikutnya.

---

## 4. Pertanyaan Analisis (Wajib Dijawab di Akhir Laporan)

1. Apa perbedaan lapisan pengamanan antara **Azure NSG / UFW** dibandingkan dengan **Nginx *Rate Limiting***? Mengapa serangan *HTTP flood* tetap bisa melumpuhkan Jetson jika hanya mengandalkan UFW tanpa *Rate Limiting* di Gateway Azure?
2. Ketika Nginx berjalan di belakang *reverse proxy* atau meneruskan *request*, mengapa pengaturan penerusan IP asli klien (`X-Real-IP` / `X-Forwarded-For`) menjadi krusial terhadap akurasi fitur *Rate Limiting* dan pencatatan *log*?
3. Mengapa mematikan VM Azure dengan `sudo poweroff` dari terminal tidak menghentikan pemotongan kredit Cloud, dan apa perbedaannya dengan status *deallocated*?

---

## 5. Bobot Penilaian & Pengumpulan

- **Hardening Infrastruktur (Setup Bersih `uas-NIM`, Swap, Non-Root Docker, SSH, HTTPS Redirect, Zero-Trust Firewall):** 35%
- **Integrasi Edge AI Klasifikasi ↔ Gateway Azure (Upload > 2 MB, Rate Limit `429`, Basic Auth):** 30%
- **Uji Ketahanan (*Crash*, *Reboot*, Persistensi Arsip, Healthcheck) & Eksperimen Mode Daya:** 20%
- **Kedalaman Analisis Laporan, Jawaban 3 Pertanyaan, & Penutupan Wajib (*Deallocate* & *Logout*):** 15%

Kumpulkan laporan dalam format **PDF** (cantumkan link repo GitHub di halaman awal) ke Google Drive menggunakan akun students UNNES pada folder **`UAS_Sesi3_NIM_Nama Lengkap`** maksimal **1 hari** setelah sesi dimulai.
