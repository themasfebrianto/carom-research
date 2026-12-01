# Uji Dash Fit pada 8 CCTV di `videos/`

**Tanggal:** 1 Desember 2026  
**Tujuan:** menerapkan SOP klasifikasi A–E (`SOP-KALIBRASI-GARIS-DASH.md`) pada video CCTV yang tersedia di `videos/`, bukan hanya pada Cawang/SVLD.  
**Pertanyaan:** bisakah garis dash di video-video ini dipakai untuk mendapatkan `f`, pose, dan homografi metrik?

---

## 1. Ringkasan

- **8 video** diperiksa; semuanya **kamera statis** (pergeseran ≤0,86 px antara dua waktu yang berjauhan).
- **2 kamera** menghasilkan fit yang layak: **BELMERA KM 25+200** dan **PLUIT KM 24+800**. Keduanya **B−** — metrik, tetapi belum ada cek independen dan `W/P/D` masih standar, belum diukur.
- **1 kamera** masuk **C** (CIAWI KM 55+050): geometri dan marka cukup, tetapi anotasi manual masih kasar; `f` bergeser ~12% saat `u` dikoreksi ~10 px.
- **4 kamera** masuk **D** (pose/relatif saja) karena melengkung, merge, atau dash terlalu sedikit.
- **1 kamera** masuk **E** (PRIOK): tidak ada garis dash, hanya garis solid.
- **Tidak ada A** karena belum ada cek objek known (kontainer/kendaraan) dan `W/P/D` belum diukur per lokasi.
- Temuan terpenting: **PLUIT yang dulu gagal ternyata bisa** setelah dua garis dash dipasangkan dengan benar. Fit lama memakai tiga dash dari dua garis berbeda; pasangan yang benar (2 garis berdampingan, 3 dash/garis) memberi `f=1003,87`, RMS `0,487 px`, dan kurva `scan-f` dengan minimum jelas.

---

## 2. Metode

1. **Uji statis.** Dua frame diambil pada waktu berbeda (30 s vs 100–300 s), lalu `phaseCorrelate`. Semua shift <1 px; tidak ada PTZ/zoom.
2. **Median temporal.** 30 frame dari segmen 30 detik, native resolution, dengan `scripts/calib_compare/video_median.py`.
3. **Deteksi/annotasi dash.** `detect_dashes.py` untuk kandidat; titik yang dipakai diperiksa pada overlay. Untuk Pluit, dua garis dash dipasangkan dari kolinearitas dan konvergensi ke VP, bukan dari urutan deteksi.
4. **Fit.** `fit_dash_line.mjs`, model 6 parameter (`f`, pitch, yaw, `h`, `Xp`, `Y0`), `W/P/D` sebagai input.
5. **Uji identifiabilitas.** `scan-f` (RMS vs `f` yang dipaku) dan fixed-f RMS.
6. **Sensitivitas.** `W`, `P`, `D` diubah pada Pluit; `W` pada BELMERA memakai sweep 3-dash yang sudah ada.
7. **Klasifikasi.** A–E sesuai SOP; B− bila tidak ada cek independen.

Perintah median dan fit (contoh Pluit):

```powershell
py scripts/calib_compare/video_median.py `
  videos/pluit_km24_800_2026-08-10.mp4 `
  --start 300 --duration 30 --n 30 --out out/pluit_med_300.png

node scripts/calib_compare/fit_dash_line.mjs `
  --frame pluit_2lane_3row `
  --dashes reports/cctv-dash-test-2026-12-01/pluit_dashes.json `
  --width 1280 --height 720 `
  --period 13 --dash-length 5 --lane-width 3.6 --lanes 2 `
  --out reports/cctv-dash-test-2026-12-01/pluit_fit `
  --scan-f 700:1400:50
```

Untuk BELMERA, tambahkan `--solid reports/cctv-dash-test-2026-12-01/belmera_solid.json --solid-offset -1`.

---

## 3. Hasil klasifikasi

| Kamera | Resolusi | Marka yang dipakai | `f` (px) | RMS (px) | Grade | Alasan |
|---|---|---:|---:|---:|---|---|
| **BELMERA KM 25+200** | 1280×720 | 4 dash + 1 solid (20 titik) | **809,32** | **0,551** | **B−** | metrik; `W` belum diukur; belum ada cek independen |
| **PLUIT KM 24+800** | 1280×720 | 2 garis dash × 3 dash | **1003,87** | **0,487** | **B−** | metrik; hanya 2 garis; tanpa solid/cek independen |
| **CIAWI KM 55+050** | 704×576 | 5 dash + 1 solid (16 titik) | **1300–1480** | **1,3–2,5** | **C** | f kondisional; anotasi manual kasar; perlu sub-piksel |
| BORR KM 03+400 | 1024×768 | 1 dash + 1 solid | — | — | **D** | jalan melengkung; `f=987` tidak valid |
| BORR KM 00+100 | 640×480 | 1 dash | — | — | **D** | merge/split; RMS 19,6 px |
| BORR KM 00+900 | 640×480 | 1 dash (2 dash) | — | — | **D** | hanya 2 dash; tidak cukup |
| CIAWI IC KM 48+200 | 640×480 | 1 dash | — | — | **D** | melengkung; `h=26 m` tidak masuk akal |
| PRIOK KM 13+200 | 1280×720 | solid saja | — | — | **E** | tidak ada garis dash |

**B−** = B tanpa cek independen (SOP §3.2): boleh untuk screening/pengukuran awal, belum untuk metrologi.

---

## 4. Kasus positif dan kondisional

### 4.1 PLUIT KM 24+800 — 2 garis dash, `f=1003,87`

**Konfigurasi:** dua garis dash berdampingan, masing-masing 3 dash, berjarak satu lebar lajur `W=3,6 m`. Tidak ada garis solid yang bisa dipakai; garis kuning median terlalu jauh (beberapa lajur), dan garis tepi kanan aus.

| Parameter | Nilai |
|---|---:|
| `f` | **1003,87 px** (lebar 1280) |
| Pitch | −1,011° |
| Yaw | −1,392° |
| `h` | 6,817 m |
| RMS | **0,487 px** |
| DoF | 12 |
| `σf` statistik | 16,30 px (**1,62%**) |
| hFOV | 65,0° |
| Rentang valid | **29–56 m** (row 0–2) |

**Scan `f`:**

| `f` | 800 | 900 | 950 | **1000** | 1050 | 1100 | 1200 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| RMS (px) | 2,098 | 1,082 | 0,687 | **0,488** | 0,622 | 0,920 | 1,571 |

Minimum jelas di ~1000; `f` teridentifikasi, bukan datar.

**Sensitivitas Pluit:**

| Kasus | `f` (px) | Δ`f` | RMS |
|---|---:|---:|---:|
| Baseline (`W=3,6`, `P=13`, `D=5`) | 1003,87 | — | 0,487 |
| `W=3,4` | 1062,74 | +5,86% | 0,488 |
| `W=3,5` | 1032,47 | +2,85% | 0,487 |
| `W=3,7` | 976,81 | −2,70% | 0,487 |
| `W=3,8` | 951,16 | −5,25% | 0,486 |
| `P=12,0` | 948,47 | −5,52% | 0,964 |
| `P=12,5` | 976,04 | −2,77% | 0,672 |
| `P=13,5` | 1031,97 | +2,80% | 0,489 |
| `P=14,0` | 1060,36 | +5,63% | 0,648 |
| `D=4,5` | 977,66 | −2,61% | 0,835 |
| `D=5,5` | 1032,22 | +2,82% | 1,084 |

`W` dan `P` adalah sumber error dominan, bukan noise piksel. `P=13`/`D=5` memberi RMS terbaik; ini mendukung rasio dash tol 5:13, tetapi bukan bukti absolut.

**Kenapa percobaan lama gagal:** `pluit_sel.json` memakai dash id 0, 15, 22 — tiga dash yang sebenarnya berasal dari dua garis berbeda (id 0/14/21 = garis kiri; id 1/15/22 = garis kanan). Dash paling bawah juga terpotong tepi citra (`yNear=719,3`). Dengan pasangan yang benar dan membuang dash terpotong, RMS turun dari 16,2 px menjadi 0,49 px.

**Batas:** hanya 2 garis, 3 dash/garis, tanpa solid; rentang kalibrasi 29–56 m, jadi **jangan ekstrapolasi ke 0–20 m** (kendaraan dekat kamera). Ini B−, bukan A.

### 4.2 BELMERA KM 25+200 — 4 dash + solid, `f=809,32`

**Konfigurasi:** satu garis dash di lajur kiri, ditambah garis kuning median tepat satu lebar lajur di kanannya; 4 dash + 20 titik solid.

| Parameter | Nilai |
|---|---:|
| `f` | **809,32 px** (lebar 1280) |
| Pitch | 15,638° |
| Yaw | −0,073° |
| `h` | 10,479 m |
| RMS | **0,551 px** |
| DoF | 26 |
| `σf` statistik | 8,43 px (**1,04%**) |
| hFOV | 76,7° |
| Rentang valid | **21–60 m** |

**Stabilitas:** fit 3 dash (tanpa dash keempat) memberi `f=811,55`; fit 4 dash memberi `f=809,32` — beda **0,27%**. Ini menunjukkan hasil tidak sensitif terhadap satu dash tambahan.

**Scan `f`:**

| `f` | 800 | 850 | 900 | 950 | 1000 |
|---:|---:|---:|---:|---:|---:|
| RMS (px) | 0,564 | 0,750 | 1,227 | 1,733 | 2,224 |

Minimum di ~800–810. Memaku `f=989,11` (GeoCalib) menaikkan RMS ke ~2,2 px — `f` jelas teridentifikasi, tetapi nilainya bergantung pada `W`.

**Sensitivitas `W` (sweep 3-dash):**

| `W` | 3,0 | 3,3 | 3,6 | 3,9 |
|---:|---:|---:|---:|---:|
| `f` | 985,3 | 890,8 | 811,6 | 744,1 |

Jika lebar lajur BELMERA sebenarnya **3,0 m**, `f≈985` — mendekati GeoCalib `989`. Ini bukan pembenaran untuk mengubah `W`; ini menunjukkan bahwa **`W` harus diukur**, karena `f` bergerak ~8–10% per ±0,3 m. Grade tetap **B−** sampai `W` diukur dan ada cek independen.

---

### 4.3 CIAWI KM 55+050 — C, `f` kondisional

**Konfigurasi:** satu garis dash di lajur kanan, ditambah garis kuning median satu lajur di kirinya; 5 dash + 16 titik solid. Jalan lurus, kamera statis (0,09 px).

| Parameter | Nilai |
|---|---:|
| `f` nominal | **1340,5 px** (lebar 704) |
| Rentang `f` karena anotasi | **1300–1480 px** |
| Pitch | 8,03° |
| Yaw | 1,48° |
| `h` | 12,23 m |
| RMS | 1,29 px (fit v2); 1,3–2,5 px antar-versi |
| DoF | 25 |
| `σf` statistik | 2,37% (tidak termasuk error anotasi) |
| Rentang valid | 35–87 m |

**Kenapa C, bukan B−:** marka dan geometri cukup, dan `scan-f` punya minimum jelas di ~1350 (RMS 1,29 px). Tetapi anotasi masih manual kasar: saat `u` digeser ~10 px, `f` bergeser dari 1477 → 1340 → 1315 (≈12%). `σf` statistik 2,37% tidak menangkap error anotasi ini. Dengan anotasi sub-piksel (zoom/clicker) dan `W` terukur, situs ini berpotensi naik ke **B**.

**Catatan:** dash di sini kecil (35–87 m dari kamera), jadi anotasi ujung dash harus ≥2 px; ini sumber error utama, bukan noise piksel.

---

## 5. Kasus negatif

| Kamera | Temuan | Grade | Jalur upgrade |
|---|---|---|---|
| **BORR KM 03+400** | Dash + solid ada, tetapi `u` dash naik 324→494 terhadap jarak (melengkung). Fit solid memberi `f=987,16`, RMS 1,436 px, tetapi model garis lurus tidak valid. | **D** | Potong segmen lurus pendek (mis. 10–20 m) dan fit ulang; atau model piecewise. |
| **BORR KM 00+100** | Merge/split; dash bercampur; fit `f=3642,65`, RMS 19,6 px. | **D** | Cari frame/segmen sebelum percabangan; kamera lain. |
| **BORR KM 00+900** | Hanya 2 dash yang bisa dipisahkan; tidak cukup untuk 6 parameter. | **D** | Median lebih panjang, anotasi manual, atau cari 3 dash. |
| **CIAWI IC KM 48+200** | Jalan melengkung; fit 3 dash memberi `h=26,0 m` (tidak masuk akal) walau RMS 1,86 px. | **D** | Segmen lurus; cek `h`; jangan pakai `f`. |
| **PRIOK KM 13+200** | Tidak ada garis dash; hanya solid kuning median dan putih tepi. Tanpa periode longitudinal, `f` tidak teridentifikasi. | **E** | Datasheet kamera, GeoCalib (pose saja), atau survei lapangan. |

**Penting:** D dan E di sini adalah **status bukti saat ini**, bukan vonis permanen. Semua punya jalur upgrade di SOP §11.3.

---

## 6. Implikasi untuk Bina Marga

- Dari 8 kamera, **2 (25%)** sudah bisa memberi `f`/pose/homografi metrik **B−** tanpa pengukuran lapangan tambahan, dan **1 lagi C** (CIAWI KM55) yang berpotensi naik ke B dengan anotasi sub-piksel; sisanya butuh segmen lurus, anotasi manual, atau anchor lain.
- **Satu garis dash saja tidak cukup** — BELMERA membuktikannya: dash-only memberi `f=1101,09` yang datar (fixed-f RMS sama). Garis kedua (solid atau dash lain) adalah yang memutus degenerasi.
- **Dua garis dash berdampingan** (Pluit) juga cukup, tanpa perlu solid. Ini penting untuk kamera tol dengan median lebar: tidak harus ada solid tepat satu lajur.
- **Klasifikasi A–E bekerja sebagai triase**: kamera D/E tidak dibuang, tetapi dicatat `missing` dan `next_step`.
- Untuk inventaris 258 kamera, urutan yang disarankan: saring statis → cari 2 garis → ukur `W/P/D` → fit → cek known. Kamera dengan satu garis tetap dicatat D/C, bukan gagal.

---

## 7. Keterbatasan

1. **`W/P/D` belum diukur di lapangan.** BELMERA dan Pluit memakai standar tol `W=3,6 m`, `P=13 m`, `D=5 m`. `f` hanya sebaik angka itu; sensitivitas `W` ±0,2 m ≈ ±5–6%.
2. **Belum ada cek independen.** Tidak ada kontainer 20 ft atau kendaraan known di frame yang dipakai; karena itu B−, bukan B/A.
3. **Satu median per kamera.** Kamera statis (shift <1 px), tetapi variasi siang/malam, hujan, dan paparan belum diuji.
4. **Rentang valid Pluit hanya 29–56 m.** Jangan pakai homografi untuk kendaraan di 0–20 m tanpa dash near-field.
5. **Anotasi masih manual.** `group_dashes.py` membantu, tetapi pemilihan garis dan dash tetap perlu diperiksa visual; pada Pluit, pengelompokan otomatis justru salah memasangkan garis.
6. **Model belum memasukkan distorsi radial.** BELMERA near/far konsisten (1,2%), tetapi kamera lain bisa lebih terdistorsi.

---

## 8. Berkas

| Berkas | Isi |
|---|---|
| `classification.csv` | Tabel lengkap 8 kamera: marka, anchor, `f`, RMS, grade, missing, next step |
| `static_check.csv` | Phase correlation dua frame per kamera |
| `pluit_dashes.json` | 6 dash (2 garis × 3) yang dipakai |
| `pluit_fit.json/.csv` | Fit Pluit `f=1003,87`, RMS 0,487 |
| `pluit_fit_scan.csv` | Scan `f` 700–1400 |
| `pluit_4dash_fit.json` | Pembanding 2 dash/garis (4 dash), `f=1034,04` |
| `pluit_sensitivity.csv` | Sensitivitas `W/P/D` |
| `pluit_fit_overlay.png` | Overlay proyeksi 6 dash |
| `belmera_dashes.json` | 4 dash yang dipakai |
| `belmera_solid.json` | 20 titik garis kuning median |
| `belmera_fit.json/.csv` | Fit BELMERA `f=809,32`, RMS 0,551 |
| `belmera_fit_scan.csv` | Scan `f` 650–1000 |
| `belmera_fit_overlay.png` | Overlay proyeksi dash + solid |
| `ciawi55_dashes.json` | 5 dash yang dipakai (anotasi manual v2) |
| `ciawi55_solid.json` | 16 titik garis kuning median |
| `ciawi55_fit.json/.csv` | Fit CIAWI KM55 `f=1340,5` (lebar 704), RMS 1,29 |
| `ciawi55_fit_scan.csv` | Scan `f` 400–1600 |
| `ciawi55_fit_overlay.png` | Overlay proyeksi 5 dash + solid |

Alat yang dipakai:

- `scripts/calib_compare/video_median.py` — median temporal dari video.
- `scripts/calib_compare/detect_dashes.py` — kandidat dash.
- `scripts/calib_compare/group_dashes.py` — bantu kelompokkan kandidat menjadi garis; **periksa overlay**.
- `scripts/calib_compare/detect_solid_line.py` — garis solid dari warna.
- `scripts/calib_compare/fit_dash_line.mjs` — fit 6 parameter + scan-f.
- `scripts/calib_compare/overlay_dash_fit.py` — overlay hasil fit.

---

## 9. Langkah berikutnya

1. **Ukur `W` di Pluit dan BELMERA** (laser, satelit, atau kontainer 20 ft). Ini satu-satunya cara menaikkan B− ke B.
2. **Cek independen** dengan kendaraan known (lebar/tinggi) pada frame yang sama.
3. **Tambah dash jauh di Pluit** (row 3–4) untuk memperpanjang rentang valid ke arah 70–80 m; hati-hati chevron/gore.
4. **Anotasi sub-piksel CIAWI KM 55** (zoom/clicker) untuk memastikan `f` stabil; potensi B jika 3 dash + solid terukur dan `W` diukur.
5. **Uji BORR KM 03** dengan segmen lurus pendek; jangan pakai model global.
6. **Uji malam/hujan** pada kamera yang sama untuk melihat stabilitas marka.
7. **Otomatisasi** pemilihan dua garis dengan RANSAC + VP, lalu validasi overlay; `group_dashes.py` adalah titik awal, bukan solusi final.

---

## 10. Satu baris

**Dash fit bekerja pada 2 dari 8 video (BELMERA, Pluit) sebagai B−, 1 (CIAWI KM55) sebagai C, dan sisanya D/E dengan alasan yang jelas. Kuncinya bukan “minimum hard reject”, tetapi punya dua garis yang benar-benar satu lajur dan anchor `W/P/D` yang diukur.**
