# H/W di Video Tes LearnPinhole

**Tanggal:** 2 Desember 2026  
**Klip:** `D:\Kerjaan\LearnPinhole\frontend\public\videos\clip-test-pengukuran.mp4`  
**Resolusi:** 480×360, 15 s, 300 frame, ~411 kbps. OpenCV melaporkan 20 fps; `ffprobe` `avg_frame_rate=20/1`, `r_frame_rate=30/1` — waktu di laporan ini memakai frame index/20 fps.  
**Pertanyaan:** seberapa akurat H (tinggi) dan W (lebar) pipeline video LearnPinhole pada klip ini?

---

## 1. Ringkasan

| Pertanyaan | Jawaban |
|---|---|
| Apakah pipeline bisa mengukur H/W? | **Ya**, tetapi hanya untuk objek yang terlihat penuh dan tidak tercampur kendaraan lain. |
| H akurat? | **Cukup stabil**: +4,2% (depan) dan +5,7% (depan 3/4) pada dua instance Avanza. |
| W akurat? | **Bergantung definisi/view**: 1,860 m pada pandangan depan **sesuai overall width termasuk spion** (body 1,730 m, +7,5%); 1,629 m pada 3/4 = lebar muka, **bukan body width**. |
| Konsisten antar instance? | **Tidak**: dua Avanza yang sama memberi W 1,629 vs 1,860 m (selisih 13,3%). Gate view/definisi wajib. |
| Truk? | **Belum layak**: dua truk dekat memberi W 3,55 dan 3,94 m, H 4,28 m (clamped); melampaui batas legal, indikasi mask/plane salah. |
| Container? | **Bukan GT bersih** di klip ini: W 2,34–2,80 m tergantung metode; H tidak teridentifikasi. |
| Klip ini bisa jadi benchmark? | **Belum**: mobil hanya ~50–70 px, di bawah gerbang 100 px SOP; ini **stress test**, bukan klaim ODOL. |

**Kesimpulan satu baris:** pada 480p, H layak untuk screening (~4–6%), sedangkan W baru layak jika pandangan depan/belakang dan spion dikeluarkan dari mask; tanpa gate itu, W bisa bergeser 13% pada model yang sama.

---

## 2. Data dan kalibrasi

Kalibrasi auto yang dipakai (`POST /api/video-autocalib`, `track=false`):

| Parameter | Nilai |
|---|---:|
| `f` | 501,814 px |
| `cx, cy` | 240, 180 |
| pitch | 4,899° |
| yaw | −1,635° |
| roll | 0,274° |
| `h` | 6,676 m (anchor lebar lajur 3,5 m) |

Baseline lama `h=6,26 m` dipakai hanya sebagai pembanding. Angka itu adalah acuan lebar kendaraan yang tidak dirinci track-nya; pada kode sekarang `select_reference` memilih **track mobil terlebar**, jadi 6,26 bukan GT yang bisa diverifikasi.

Kandidat yang diukur:

| Tag | Waktu | Model | View | GT body W/H | Catatan |
|---|---:|---|---|---:|---|
| `avanza_putih_t1` | 1,0 s | Toyota Avanza gen3 (visual) | depan 3/4, `side_ratio` 0,29 | 1,730 / 1,700 | lajur kanan, mask utuh |
| `avanza_gelap_t8` | 8,0 s | Toyota Avanza gen3 (visual) | depan, `side_ratio` 0,13 | 1,730 / 1,700 | lajur kanan, dekat tepi bawah |
| `mpv_t56` | 5,6 s | Honda Mobilio? (tentatif) | depan | 1,730 / 1,700 | truk hijau di belakang; **tidak dipakai** untuk akurasi |
| `suv_t43` | 4,3 s | tidak pasti | 3/4 | — | tanpa GT |
| `truk_merah_t5` | 5,0 s | truk medium | belakang | — | sanity |
| `truk_box_t14` | 14,0 s | truk box | belakang | — | sanity |

GT yang dipakai adalah **body width tanpa spion** dan **tinggi atap tanpa antena/rak** dari spesifikasi pabrikan. Untuk Avanza, overall width dengan spion ≈ 1,860 m (body 1,730 + ~0,130 m), mengikuti temuan `reports/body-w-2026-12-02/`.

---

## 3. Metode

Pipeline LearnPinhole **tidak diubah**: H diambil dari `dims[0]` dan W dari `dims[1]` yang sudah dikembalikan `fit_tangent_box`/`video_track`.

1. Jalankan `app.video_track.track_video` dengan `stride=1` pada pose auto; karena `MAX_SAMPLES=240`, 300 frame menjadi **150 sampel** (stride efektif 2, 10 fps). Simpan semua box per sampel.
2. Pilih instance manual lewat bbox + track ID + window 0,4 detik; buang box yang track ID-nya berpindah kendaraan.
3. Gate: `hull_iou ≥ 0,85`, mask tidak menyentuh tepi frame, kontak tanah dan atap terlihat, `side_ratio` dicatat untuk memisahkan pandangan depan dari 3/4.
4. Ambil median H/W dari frame yang lolos gate. W dari tepi bawah bidang tanah, H dari triangulasi atap; **L tidak dinilai**.
5. Ulangi H/W pada tiga anchor skala: lajur 3,5 m (`h=6,676`), Avanza putih (`h=7,090`), baseline lama (`h=6,260`). Karena box piksel tidak berubah oleh skala dunia seragam, H/W diskalakan linear terhadap `h`.
6. Bandingkan dengan body GT, overall GT, dan rasio H/W (bebas skala).

---

## 4. Hasil

### 4.1 Per instance (anchor lajur 3,5 m)

| Instance | View | side | depth | n | W ukur | W body GT | Δ body | W overall GT | Δ overall | H ukur | H GT | Δ H | H/W Δ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Avanza putih | depan 3/4 | 0,29 | 17,3 m | 2 | 1,629 | 1,730 | −5,8%* | 1,860 | −12,4%* | 1,796 | 1,700 | **+5,7%** | +12,2% |
| Avanza gelap | depan | 0,13 | 17,0 m | 4 | 1,860 | 1,730 | **+7,5%** | 1,860 | **0,0%** | 1,772 | 1,700 | **+4,2%** | −3,0% |

\*W pada 3/4 adalah lebar muka, bukan body/overall width; angka ini hanya menunjukkan bias view, bukan error W body.

**Bacaan:**

- **H** kedua instance berada dalam +4,2% sampai +5,7% (7–10 cm). Ini hasil yang wajar untuk 480p.
- **W Avanza gelap** 1,860 m konsisten dengan **overall width termasuk spion**. Terhadap body width, angkanya +7,5%; spion menjelaskan hampir seluruh selisih.
- **W Avanza putih** 1,629 m lebih dekat ke body width, tetapi pandangannya 3/4 (`side_ratio` 0,29). W pada 3/4 adalah lebar muka, bukan body width; angka ini **tidak boleh** dipakai sebagai error body W.
- Rasio H/W Avanza putih +12,2% (terlalu tinggi/sempit), Avanza gelap −3,0%. Pandangan 3/4 dan mask putih yang kontras rendah adalah penyebab paling mungkin, bukan kalibrasi.
- H 1,796 pada Avanza putih bisa termasuk **roof rail/antena**; pabrikan 1,700 biasanya tanpa rail. Sebagian +5,7% adalah definisi, bukan geometri.

### 4.2 Split view dan definisi

| Kelompok | n | W error vs body | W error vs overall | H error |
|---|---:|---:|---:|---:|
| Semua bersih | 2 | bias +0,8%, MAE 6,7% | — | bias +4,9%, MAE 4,9% |
| **Depan** | 1 | **+7,5%** | **0,0%** | **+4,2%** |
| 3/4 | 1 | −5,8% (tidak comparable) | −12,4% (tidak comparable) | +5,7% |

Untuk baris 3/4, kedua angka W hanya menunjukkan bias view; W yang terukur adalah lebar muka, bukan body/overall. MAE gabungan 6,7% menyesatkan karena dua error W punya tanda berlawanan. Yang bisa diklaim:

- **Pandangan depan + mask yang menyertakan spion** memberi **overall width** yang akurat (0,0% pada 1 instance).
- **Body width** membutuhkan mask body-only atau pengurangan spion ~0,13 m; tanpa itu, W body terbaca +7,5%.
- **3/4 view** harus ditolak untuk W body. Gate `side_ratio < 0,2` memisahkan kedua instance ini dengan bersih (0,13 vs 0,29).

### 4.3 Sensitivitas anchor

| Anchor | h (m) | Avanza putih W / H | Avanza gelap W / H |
|---|---:|---:|---:|
| Lajur 3,5 m | 6,676 | 1,629 / 1,796 | 1,860 / 1,772 |
| Avanza putih | 7,090 | 1,730 / 1,908 | 1,976 / 1,882 |
| Baseline lama | 6,260 | 1,527 / 1,684 | 1,744 / 1,662 |

- Anchor Avanza putih membuat W instance itu **0% by construction**, tetapi membuat instance lain +14,2% (W) dan +10,7% (H). Anchor ini **tidak transferable**; jangan dipakai.
- Baseline lama `h=6,26` kebetulan membuat Avanza gelap W +0,8% dan H −2,2%, tetapi Avanza putih W −11,7%. Perbaikan itu adalah **kebetulan skala**, bukan validasi; `h=6,26` adalah baseline lama dari acuan kendaraan yang tidak dirinci, bukan pengukuran independen.
- Tidak ada satu skala yang membuat W dan H dua instance sama-sama benar. Rasio H/W (bebas skala) tetap +12,2% untuk Avanza putih dan −3,0% untuk Avanza gelap.

### 4.4 App track-level vs per-frame

Track summary dari endpoint **tidak salah**, tetapi ia merata-ratakan semua jarak/view dalam satu track. Perbandingan dengan window dekat yang digate:

| Track | Kendaraan | frame | W app | H app | W gated | H gated |
|---|---|---:|---:|---:|---:|---:|
| 4 | Avanza putih | 10 | 1,620 | 1,729 | 1,629 | 1,796 |
| 12 | Avanza gelap | 7 | 1,838 | 1,799 | 1,860 | 1,772 |

- Pada window yang dipakai, track 4 dan 12 konsisten dengan kendaraan yang sama. (Track 15 adalah kendaraan lain di sisi kiri, bukan lanjutan Avanza gelap.)
- Untuk Avanza putih, H track 1,729 justru lebih dekat ke GT 1,700 daripada H window dekat 1,796; track memuat frame jauh yang H-nya lebih rendah. Ini menunjukkan **pilihan window mengubah H sekitar 4%**.
- Track summary tidak punya informasi `side_ratio` per view, jadi ia tidak bisa memisahkan W depan dari W 3/4. Gate per-frame tetap diperlukan untuk klaim body W.
- `dims_spread` dan label `confidence` di endpoint **tidak** menangkap bias view/definisi ini.
- Rentang H dari dua protokol adalah **+1,7%…+5,7%**; angka +4,2%…+5,7% di ringkasan memakai protokol window dekat yang sama untuk kedua instance.

**Efek gate kualitas:** pada Avanza putih, gate `hull_iou ≥ 0,85` membuang frame t=0,9 (IoU 0,849); H median turun dari **1,854 m (+9,1%)** menjadi **1,796 m (+5,7%)**, W hampir tidak berubah (1,627→1,629). Pada Avanza gelap tidak ada frame yang dibuang. Jadi gate IoU sederhana menghilangkan satu outlier yang membuat error H +9,1%, tanpa mengubah W.

### 4.5 Truk: sanity check

| Tag | W ukur | H ukur | Batas legal W/H | Status |
|---|---:|---:|---:|---|
| Truk terpal merah t=5 | 3,549 | 3,731 | 2,500 / 4,200 | **W false positive**; mask menyentuh tepi kiri/lajur berbeda |
| Truk box putih t=14 | 3,938 | 4,280 (clamped) | 2,500 / 4,200 | **W dan H over**; kemungkinan muatan lebar atau mask tercampur |

Tidak ada GT truk di klip ini. Dua angka di atas bukan error akurasi, tetapi bukti bahwa **W/H truk dekat belum bisa dipercaya** dengan satu bidang tanah dan mask YOLO mentah. Truck yang lebih jauh (W 2,1–2,4 m) terlihat masuk akal, tetapi tetap tanpa GT.

### 4.6 Container: soft check, bukan GT

| Kasus | W | H | Z0 | L | IoU | Catatan |
|---|---:|---:|---:|---:|---:|---|
| 3D box, H=2,591 dipaku | 2,795 | 2,591 | 1,472 | 4,232 | 0,906 | +14,6% vs ISO W 2,438 |
| Fit crop lama (dokumen) | 2,344–2,574 | 2,591 | 1,0–1,2 | 5,0–6,9 | 0,92–0,94 | −3,9%…+5,6%; metode berbeda |
| Rear-face, Z0=1,15 | 2,799 | 2,994 | 1,150 | — | 0,670 | H +15,5%, IoU rendah |
| Rear-face, Z0 bebas | 2,798 | 2,999 | 1,399 | — | 0,744 | Z0 fisik tidak konsisten |

Baris "fit crop lama" adalah angka yang sudah ada di `D:\Kerjaan\LearnPinhole\docs\uji-video\container-learnpinhole\fit_blue.json` dan `fit_blue_red.json`; baris lainnya dihasilkan ulang oleh `scripts/learnpinhole_wh_container.py` pada frame 7,5 s.

**Bacaan:** W container bergeser 2,34–2,80 m (19%) tergantung parameterisasi; H tidak teridentifikasi dengan Z0 chassis yang wajar. Container berada di **lajur kiri**; hasil ini konsisten dengan bidang tanah lajur kiri yang berbeda dari bidang kalibrasi, tetapi batas mask container-only yang tidak sempurna juga bisa menjelaskan sebagian. Jangan pakai container sebagai anchor di klip ini.

---

## 5. Error budget

Pada depth ≈17 m dan `f=502 px`:

- 1 px lateral ≈ `z/f` = 17/502 = **3,4 cm**.
- Body Avanza 1,73 m pada depth itu hanya ~50–70 px; 1 px ≈ **1,5–2% W**.
- Error W terhadap body yang teramati 10–13 cm ≈ **3–4 px**; pada 3/4, selisih terhadap overall 23 cm. Error H 7–10 cm ≈ **2–3 px**.

Jadi sebagian besar error yang terukur berada di **lantai piksel/mask 480p**, bukan kegagalan geometri; sisanya definisi (spion/roof rail). Dengan 2–3 px bias tepi mask, W 1,7 m sudah bergeser 6–10%. Untuk mendapat <5%, perlu objek lebih besar (≥100 px), mask body-only, atau resolusi lebih tinggi.

---

## 6. Putusan

| Pertanyaan | Putusan |
|---|---|
| H layak? | **Layak screening** pada frame bersih: +4,2% (depan) dan +5,7% (3/4). |
| W layak? | **Hanya dengan gate**: pandangan depan/belakang dan definisi body vs overall yang eksplisit. |
| Body W otomatis? | **Belum**: mask YOLO bisa memasukkan spion; tanpa mirror exclusion, W body bias +7,5%. |
| 3/4 view? | **Tolak untuk W body**; H masih boleh. |
| Truk/container? | **Belum**: W 3,5–3,9 m dan H 4,28 m pada truk dekat; container H tidak teridentifikasi. |
| Klip ini benchmark? | **Bukan**: 50–70 px, di bawah gerbang 100 px SOP; ini stress test. |
| Skala absolut? | Tidak bisa diklaim lebih baik dari ~6% (lajur 3,5 m vs anchor kendaraan). |

**Camera-agnostic?** Secara **kode/geometri** ya: tidak ada model khusus kamera; pipeline hanya butuh `f, cx, cy, pitch, yaw, roll, h` + mask + pinhole. Cawang 1280p dan LearnPinhole 480p berjalan dengan kode yang sama. Tetapi **kalibrasi hanya syarat perlu, bukan cukup**: resolusi/piksel, view, definisi mask (spion), bidang tanah per carriageway, bentuk objek, dan kualitas kalibrasi tetap menentukan. Klaim “selama terkalibrasi pasti bisa” tidak sah tanpa validasi 10–20 objek known-dimension per kamera.

**Rekomendasi operasional:**

1. Gate `side_ratio < 0,2` untuk W; `hull_iou ≥ 0,85`; tolak mask yang menyentuh tepi frame.
2. Pakai mask body-only atau clip spion; laporkan W body dan overall terpisah.
3. Jangan memakai track summary mentah saat track ID bisa berpindah; pilih instance per window dan cek overlay.
4. Untuk truk/container, ukur bidang tanah per carriageway dan pakai mask container-only; jangan campur dengan bidang mobil.
5. Untuk klaim <5%, pakai klip ≥720p dengan kendaraan ≥100 px atau pengukuran lapangan.

---

## 7. Batas

- Tidak ada GT lapangan; pembanding adalah spesifikasi pabrikan/ISO, bukan pengukuran.
- Identifikasi model dari crop 480p bisa bergeser 1–2 cm (Avanza vs Veloz/Mobilio).
- H pabrikan bisa berbeda karena rak atap/antena; W pabrikan bisa berbeda karena spion.
- Hanya dua instance Avanza yang punya GT; n terlalu kecil untuk klaim populasi.
- Window hanya 0,4 s; sampling efektif 10 fps (150 dari 300 frame) karena `MAX_SAMPLES=240`; belum ada fusi multi-frame panjang.
- Dua carriageway belum tentu sebidang; hasil container/truk kiri menunjukkan masalah ini.
- Waktu memakai 20 fps OpenCV; `ffprobe` menunjukkan 30 fps `r_frame_rate`, jadi jangan membandingkan timestamp dengan alat lain.

---

## 8. Reproduksi

```powershell
# 1) tracker + instance + overlay (LearnPinhole venv, ultralytics + cv2)
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\learnpinhole_wh_eval.py

# 2) container W/H (geoenv, scipy + cv2)
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\learnpinhole_wh_container.py

# 3) tabel laporan
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\learnpinhole_wh_report.py
```

`learnpinhole_wh_eval.py` meminta `stride=1`, tetapi tracker membatasi 300 frame menjadi **150 sampel** (stride efektif 2, 10 fps) dan butuh beberapa menit di CPU. Untuk mengulang hanya instance tanpa tracker, pakai `--skip-track` selama `out/learnpinhole-wh/track.json` masih ada.

---

## 9. Artefak

| Berkas | Isi |
|---|---|
| `summary.csv` | Per instance: W/H, body/overall GT, error, aspect, view |
| `gate_effect.csv` | Efek gate `hull_iou ≥ 0,85` (raw vs gated) |
| `anchors.csv` | H/W di tiga anchor skala |
| `per_frame.csv` | Semua frame yang lolos/terpakai |
| `trucks.csv` | Sanity truk vs batas legal |
| `container.csv` | Container W/H dan percobaan rear-face |
| `metrics.json` | Agregat per anchor dan view |
| `instances.json` | Data instance + anchors + container |
| `out/learnpinhole-wh/overlays/*.png` | Overlay mask + box untuk tiap instance |
| `out/learnpinhole-wh/container/container_*_overlay.png` | Overlay container |

Skrip:

- `scripts/learnpinhole_wh_eval.py`
- `scripts/learnpinhole_wh_container.py`
- `scripts/learnpinhole_wh_report.py`
