# SVLD: `f` dari Marka Lajur — Standar BrnoCompSpeed

**Tanggal:** 1 Desember 2026  
**Pertanyaan:** dengan standar marka yang benar, apakah `f` bisa didapat dari garis lajur SVLD, bukan dari kotak kendaraan?

**Jawaban singkat:** **bisa.** Dua scene highway yang lurus memberi `f` dalam **−2,15% s/d −2,52%** (`session0_right`, dua median) dan **−1,92%** (`session6_right`) terhadap GT XML, RMS **2,0–3,2 px**. Kuncinya bukan model baru, melainkan koreksi standar marka: **lebar lajur 3,5 m, periode 9 m, dan panjang dash 1,5 m** — bukan 3 m seperti asumsi awal.

---

## 1. Temuan standar marka

Scene A–C SVLD (`session0_centre`, `session0_right`, `session6_right`) berasal dari **BrnoCompSpeed**. Standar jalan yang dilaporkan untuk dataset itu:

| Parameter | Nilai | Bukti |
|---|---:|---|
| Lebar lajur | **3,5 m** | proyeksi GT jatuh tepat di garis; pengukuran marka 3,48–3,67 m |
| Periode antar dash | **9 m** | jarak antara awal marka panjang |
| Panjang dash | **1,5 m** | panjang komponen dash di citra, cocok dengan proyeksi 1,5 m |
| Marka panjang | 3 m | ada di dataset, tetapi bukan dash yang dipakai fit ini |

**Koreksi penting:** `scripts/svld_lane_fit.py` memakai `LANE_W` 3,00/2,70/3,20/3,25 m dan tidak memakai periode/dash. Dengan `W=3,2` saja `f` sudah bias sekitar **−9%**; dengan asumsi dash 3 m, ujung dash diproyeksikan **2× terlalu jauh** sehingga `f` bergeser puluhan persen. Ini menjelaskan **0/45** lane fit lama — bukan geometrinya yang gagal.

---

## 2. Metode

1. **Median temporal 40 frame** per scene. Kendaraan hilang, marka dan garis solid bersih. Contoh: `out/svld_dash_test/*_median40.png`.
2. **Garis dan fase dash awal** dari kamera GT XML. GT hanya dipakai untuk menempatkan jendela pencarian — pengganti anotasi manual — bukan untuk menghitung `f`.
3. **Refinement ke citra:** endpoint dash disampel sepanjang garis proyeksi dengan maksimum pada jendela tegak lurus ±6 px; garis solid di-refine dari centroid kecerahan per baris.
4. **Fit `f` bebas** dengan `scripts/calib_compare/fit_dash_line.mjs`:
   `--lane-width 3.5 --period 9 --dash-length 1.5 --solid-offset -2`
   (garis solid adalah tepi kanan, dua lajur dari dash; offset −2).

Model memakai satu garis dash + satu garis solid, lebar lajur 3,5 m, periode 9 m, dan panjang dash 1,5 m. `f`, pitch, yaw, `h`, posisi longitudinal, dan offset lateral dioptimasi; `f` tidak dipaku.

---

## 3. Hasil

| Scene | Dash | `f` fit (px) | `f` GT (px) | Δ`f` | RMS | pitch fit / GT | `h` fit / GT |
|---|---:|---:|---:|---:|---:|---:|---:|
| **session0_right** (40 frame awal) | 5 (baris 3–7) | **3893,48** | 3994,17 | **−2,52%** | **2,01 px** | 9,226° / 9,006° | 8,116 / 8,071 m |
| **session0_right** (40 frame akhir) | 5 (baris 3–7) | **3908,10** | 3994,17 | **−2,15%** | **2,06 px** | 9,207° / 9,006° | 8,123 / 8,071 m |
| **session6_right** | 4 (baris 3–6) | **3319,22** | 3384,25 | **−1,92%** | **3,21 px** | 15,575° / 15,066° | 8,219 / 8,126 m |
| session0_centre | 7 (4 proyeksi + 3 refine) | 2877,92 | 2878,13 | −0,01% | 4,65 px | 10,245° / 10,241° | 10,141 / 10,119 m |

Catatan:

- `session0_right` dan `session6_right` memakai **hanya dash hasil refinement citra** (5 dan 4 dash) + garis solid hasil refinement. Ini hasil yang paling jujur.
- **Stabilitas median:** dua median independen `session0_right` (40 frame awal vs 40 frame akhir) memberi `f=3893,48` dan `3908,10`; spread **0,37%**. Ini bukan satu frame kebetulan.
- `session0_centre` adalah **cek konsistensi**, bukan uji buta: 4 dari 7 dash masih memakai titik proyeksi GT. Jalan scene ini juga melengkung, sehingga model garis lurus lebih lemah.
- `sigma f` statistik 0,69% (s0r), 1,84% (s6r), 1,17% (s0c). Angka ini hanya noise fitting, bukan batas akurasi; error sistematis dari anotasi/standar lebih besar.
- yaw fit memakai konvensi tanda yang berlawanan dengan `theta` SVLD; yang dibandingkan adalah magnitudonya. Selisih magnitudo: 0,08° (s0r), 0,35° (s6r), 0,11° (s0c).

Visual: `s0r_ref4b_overlay.jpg`, `s0r_last_ref_overlay.jpg`, `s6r_ref5b_overlay.jpg`, `s0c_ref5b_overlay.jpg`. Titik merah/hijau adalah ujung dash; titik magenta adalah garis solid.

---

## 4. Kenapa lane fit lama 0/45

| Masalah | Dampak |
|---|---|
| `LANE_W` 3,2–3,25 m, bukan 3,5 m | `f` bias −8% s/d −14% sebelum noise |
| Asumsi dash 3 m, padahal 1,5 m | ujung dash 2× terlalu jauh; `f` bisa +19% (s6r dengan dash 3) |
| Ekstraksi LSD/Hough pada citra asli | garis terkelompok salah; RMS 11–139 px |
| Tanpa median temporal | kendaraan menutup garis solid |
| 3 garis lajur tanpa periode dash | assignment garis rapuh |

Dengan median, standar yang benar, dan refinement endpoint, RMS turun ke **2–3 px** dan `f` masuk **<3%**.

---

## 5. Batas

1. **Anotasi masih GT-guided.** GT XML dipakai untuk menempatkan garis/fase awal. Uji ini membuktikan **geometri + standar**, bukan detektor garis otomatis. Untuk produksi, langkah yang sama harus dijalankan dengan anotasi manual (3–4 garis) atau lane detector.
2. **Hanya 2 scene lurus** yang dianggap uji buta. `session0_centre` melengkung dan partly proyeksi.
3. **Dash dekat (baris 1–2) gagal di-refine** karena terpotong tepi/oklusi; fit memakai 5 dan 4 dash. Lebih banyak dash/frame akan menstabilkan.
4. **`dash=1.5` berlaku untuk garis yang diuji.** Jangan langsung pakai 1,5 m untuk semua garis; BrnoCompSpeed juga punya marka panjang 3 m. Cek panjang dash per line.
5. **`h` ikut di-fit**, bukan input. `h` hasil fit 8,12–8,22 m (GT 8,07–8,13 m), konsisten.
6. **`session0_right` sudah dua median** (40 frame awal/akhir, spread 0,37%); scene lain masih satu median. Distribusi `f` dari 5–10 median independen belum diukur.

---

## 6. Langkah berikutnya

1. **Anotasi manual tanpa GT**: klik 3–4 garis lajur + satu solid pada 5–10 frame/scene; jalankan fit yang sama. Target: `f` <5%, RMS <3 px.
2. **Uji 5–10 median independen** per scene; median `f` dan IQR. Ini mengganti satu titik dengan distribusi.
3. **Uji `session0_centre`** dengan model garis lokal/kuadratik atau potong segmen lurus dekat kamera.
4. **Bawa ke Cawang** dengan `W=3,60`, periode 13 m, dash 5 m; bandingkan `f=1082,58` dan kontainer 20 ft.
5. **0cam/1cam**: standar urban China; `W=3,0–3,5`, periode 6/10/15 m, dash 2/3/4 m. Jangan pakai standar highway.
6. **Otomatisasi**: lane detector (CLRNet/UFLD) atau segmentasi marka; fase dash dari periode; solid dari edge line. Manual tetap jalur tercepat untuk membuktikan batas.

---

## 7. Berkas dan reproduksi

Artefak di folder ini:

| Berkas | Isi |
|---|---|
| `s0r_5dash_fit.json` | fit `session0_right` (40 frame awal), 5 dash citra, `f=3893,48` |
| `s0r_last_5dash_fit.json` | fit `session0_right` (40 frame akhir), 5 dash citra, `f=3908,10` |
| `s6r_4dash_fit.json` | fit `session6_right`, 4 dash citra, `f=3319,22` |
| `s0c_ref5b_fit.json` | cek konsistensi `session0_centre`, `f=2877,92` |
| `*_scan.csv` | profil RMS vs `f` |
| `s0r_dashes_5.json`, `s6r_dashes_4.json`, `s0c_dashes_7.json` | endpoint dash yang dipakai |
| `s0r_solid.json`, `s6r_solid.json`, `s0c_solid.json` | titik garis solid |
| `*_overlay.jpg` | overlay ujung dash + garis solid (termasuk median awal/akhir `session0_right`) |

Reproduksi fit (tanpa menjalankan ulang anotasi):

```powershell
node scripts\calib_compare\fit_dash_line.mjs `
  --frame s0r_5dash `
  --dashes reports\svld-lane-f-2026-12-01\s0r_dashes_5.json `
  --width 1920 --height 1080 `
  --lane-width 3.5 --period 9 --dash-length 1.5 `
  --solid reports\svld-lane-f-2026-12-01\s0r_solid.json --solid-offset -2 `
  --scan-f 3000:5000:100 `
  --out out\svld_dash_test\s0r_5dash_fit

node scripts\calib_compare\fit_dash_line.mjs `
  --frame s6r_4dash `
  --dashes reports\svld-lane-f-2026-12-01\s6r_dashes_4.json `
  --width 1920 --height 1080 `
  --lane-width 3.5 --period 9 --dash-length 1.5 `
  --solid reports\svld-lane-f-2026-12-01\s6r_solid.json --solid-offset -2 `
  --scan-f 2500:4500:100 `
  --out out\svld_dash_test\s6r_4dash_fit
```

Prototipe anotasi/refinement ada di `out/svld_dash_test/` (gitignored): `make_median.py`, `make_dash_json_gt.py`, `refine_gt_dashes.py`. Setelah dirapikan, ketiganya layak dipromosikan ke `scripts/`.
