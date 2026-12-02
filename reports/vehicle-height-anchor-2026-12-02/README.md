# Dash + tinggi kendaraan (SUV/tall car) sebagai anchor skala — uji Cawang

**Tanggal:** 2 Desember 2026  
**Tujuan:** menguji apakah tinggi kendaraan yang sudah tervalidasi dari mask (3D box fit, bukan bbox) bisa menjadi anchor skala untuk dash fit, tanpa lebar lajur as-built.  
**Situs/data:** Cawang 1280x720; 4 kendaraan face/rear dari `out/suv-w-test`; `W` acuan 3,6 m; dash `P=13`, `D=5`.

---

## 1. Ringkasan

1. **Dash fit saja tidak bisa memilih W.** Untuk W 3,0–3,9 m, RMS tetap 1,271–1,275 px; `f` bergerak 1301→998 px. Ini degenerasi yang sudah diketahui.
2. **Box kendaraan dengan H fixed memberi kurva IoU dengan optimum interior.** Mean IoU: W=3,50 → 0,9283; W=3,60 → 0,9280; W=3,30 → 0,9269; W=3,90 → 0,9224; W=3,00 → 0,9161. 3,5 dan 3,6 praktis seri, tetapi 3,0/3,9 jelas ditolak.
3. **Lebar body kendaraan adalah selector yang lebih tajam.** Error absolut lebar body hasil fit vs lebar pabrik: W=3,60 → **3,34%**; W=3,50 → 6,73%; W=3,30 → 14,76%; W=3,90 → 12,98%; W=3,00 → 22,24%. Jadi combo memilih **W=3,60**.
4. **Rasio langsung gagal kalau lane width diambil dari pasangan garis citra.** Median `W_est` = 5,38 m (range 3,63–6,57), karena pasangan garis/depth-nya salah. Kalau lane width diproyeksikan tepat di depth box, hasilnya 3,605 m — tetapi itu memakai `W=3,6` sebagai referensi, jadi bukan pengukuran independen. **Jangan pakai rasio sederhana tanpa joint fit/annotasi.**
5. **Kesimpulan:** combo dash + tinggi/lebar kendaraan **bisa menjadi selector W** di Cawang, asal memakai model kendaraan yang diketahui (H dan W body) dan minimal 3–5 kendaraan. Ini bukan pengganti as-built untuk metrologi, tetapi cukup untuk memilih kandidat 3,25/3,50/3,60 tanpa input manual per run.

---

## 2. Metode

### 2.1 Kamera per kandidat W

`scripts/dash_cameras_by_w.py` menjalankan dash fit engine pada `cawang_median.png` untuk W 3,0–3,9 m, dengan `P=13`, `D=5`. Pasangan dash terbaik (7 dash) dipakai untuk semua W. Output: `cameras_by_w.json`.

### 2.2 Box kendaraan

`scripts/vehicle_box_iou_by_w.py` memakai kamera tiap W, lalu memproyeksikan box 3D kendaraan dengan **H fixed** (tinggi pabrik) dan memfit `X/Y/yaw/L/W` ke mask YOLO-seg. Ini metode yang sama dengan `out/suv-w-test/fit_suv.py` / `scripts/wh_validate.py` (H fixed → fit W). IoU dan lebar body hasil fit dibandingkan dengan lebar body pabrik.

Kendaraan uji (4, dua kiri dan dua kanan):

| Tag | Model | H (m) | W body (m) |
|---|---|---:|---:|
| `t000_3` | Toyota Innova Zenix | 1,795 | 1,850 |
| `t180_2` | Mitsubishi Xpander 2022 | 1,730 | 1,750 |
| `t480_2` | Honda CR-V 2017 | 1,679 | 1,855 |
| `t530_1` | Mitsubishi Pajero Sport | 1,805 | 1,815 |

### 2.3 Uji rasio langsung

`scripts/vehicle_height_anchor_test.py` menghitung `W = H × lane_px / height_px` dengan dua cara:

- **image**: `lane_px` dari garis dash citra pada baris pusat kendaraan.
- **aligned**: `lane_px` diproyeksikan di depth box memakai `W=3,6` (referensi, bukan independen).

---

## 3. Hasil

### 3.1 Kamera dash per W

| W (m) | f (px) | h (m) | RMS (px) | f-sigma (%) |
|---:|---:|---:|---:|---:|
| 3,00 | 1300,9 | 7,36 | 1,2710 | 2,245 |
| 3,20 | 1218,9 | 7,85 | 1,2720 | 2,248 |
| 3,30 | 1181,6 | 8,09 | 1,2725 | 2,250 |
| 3,40 | 1146,5 | 8,33 | 1,2730 | 2,251 |
| 3,50 | 1113,4 | 8,58 | 1,2735 | 2,253 |
| **3,60** | **1082,1** | **8,82** | **1,2739** | **2,254** |
| 3,70 | 1052,5 | 9,06 | 1,2740 | 2,256 |
| 3,80 | 1024,5 | 9,30 | 1,2750 | 2,257 |
| 3,90 | 997,8 | 9,55 | 1,2753 | 2,258 |

RMS nyaris datar: dash fit tidak bisa memilih W.

### 3.2 Box kendaraan per W

| W (m) | mean IoU | mean abs error lebar body | median abs error |
|---:|---:|---:|---:|
| 3,00 | 0,9161 | 22,24% | 24,09% |
| 3,30 | 0,9269 | 14,76% | 15,71% |
| 3,50 | **0,9283** | 6,73% | 7,49% |
| 3,60 | 0,9280 | **3,34%** | **4,10%** |
| 3,90 | 0,9224 | 12,98% | 12,17% |

IoU punya optimum interior di 3,5–3,6; error lebar body memilih 3,6 dengan jelas.

### 3.3 Per kendaraan di W=3,60

| Tag | Model | H (m) | CarW fit (m) | W body pabrik (m) | Error | IoU |
|---|---|---:|---:|---:|---:|---:|
| `t000_3` | Innova Zenix | 1,795 | 1,766 | 1,850 | −4,5% | 0,9340 |
| `t180_2` | Xpander | 1,730 | 1,686 | 1,750 | −3,7% | 0,9469 |
| `t480_2` | CR-V | 1,679 | 1,849 | 1,855 | −0,3% | 0,8927 |
| `t530_1` | Pajero Sport | 1,805 | 1,727 | 1,815 | −4,8% | 0,9383 |

Error lebar body konsisten negatif kecil (mask body kadang tidak sampai bibir terluar), bukan acak.

### 3.4 Uji rasio langsung

| Metode | Median W_est | Range | Catatan |
|---|---:|---:|---|
| Bbox + lane bases (uji awal) | 3,24 m | 2,67–4,13 | Height bbox ikut diagonal/shadow |
| Box height + lane citra | 5,38 m | 3,63–6,57 | Pasangan garis/depth salah untuk 3 kendaraan |
| Box height + lane di depth box (referensi W=3,6) | 3,605 m | 3,602–3,614 | Sirkular; hanya menunjukkan geometri konsisten |

Rasio langsung sensitif pada pemilihan pasangan garis dan baris/depth. Candidate loop box kendaraan lebih stabil.

---

## 4. Interpretasi

- **Dash fit mengunci kamera per W**, tetapi tidak memilih W: RMS datar.
- **Box kendaraan dengan H fixed** menambahkan informasi vertikal; IoU-nya punya optimum interior, bukan monoton seperti anchor Higer bus (single box + f bebas). Di sini kamera sudah dikunci oleh dash fit untuk tiap W, jadi box kendaraan berperan sebagai cek, bukan satu-satunya sumber f.
- **Lebar body kendaraan** adalah selector yang lebih tajam daripada IoU: W=3,6 memberi error 3,34%, W=3,5 sudah 6,73%, W=3,9 12,98%.
- Jadi combo yang paling masuk akal: **dash candidates + box kendaraan dengan H dan W body model-specific**, bukan median class buta dan bukan rasio sederhana.
- Tinggi class median 1,70 m tetap berguna sebagai fallback; lebar body class median 1,7 m terlalu rendah (median model 1,772 m) dan tidak cukup untuk memilih 3,5 vs 3,6.

---

## 5. Batas

- Satu situs (Cawang), 4 kendaraan, satu frame/median; belum multi-frame/multi-site.
- Box fit memakai kamera dash per W (bukan joint fit penuh); `X/Y/yaw/L/W` bebas, `H` fixed.
- 3,5 vs 3,6 secara IoU beda 0,0003 (praktis seri); lebar body yang memutuskan.
- Model/H/W kendaraan diambil dari `out/suv-w-test/vehicles.json`; di produksi perlu model classifier atau pilihan operator.
- Face/rear view; 3/4 tidak valid untuk lebar (riset `view_gate`: 7 face lolos, 15 three-quarter gagal).
- Body width, bukan overall (spion +0,13–0,15 m); muatan/roof rail dapat menggeser tinggi.
- Jalan lurus; jalan melengkung (BORR/Pluit) tidak valid.
- Jangan auto-activate sebagai `measured`; ini selector/conditional, bukan metrologi.

---

## 6. Langkah berikutnya

1. Tambah 3–5 kendaraan/model dan view gate yang lebih ketat; uji multi-frame Cawang.
2. Uji **BELMERA dash + solid** (W belum diketahui) dengan loop yang sama; solid line memberi batas lajur kedua.
3. Ganti loop diskret dengan **joint fit** dash + solid + box kendaraan, atau jadikan W/H kendaraan sebagai prior lunak.
4. Integrasi engine: known-object `vehicle` (H/W body model-specific), kandidat W, median 3–5 kendaraan, gate error W <5% dan spread <0,15 m; konfirmasi operator.
5. Kontainer ISO 20/40 ft tetap prioritas bila ada; class median 1,7 m hanya fallback.

---

## 7. Berkas

| Berkas | Isi |
|---|---|
| `scripts/dash_cameras_by_w.py` | Kamera dash per kandidat W |
| `scripts/vehicle_box_iou_by_w.py` | Box kendaraan per W; IoU + lebar body |
| `scripts/vehicle_height_anchor_test.py` | Uji rasio tinggi kendaraan vs lebar lajur |
| `out/vehicle_height_anchor/cameras_by_w.json` | Kamera per W |
| `out/vehicle_height_anchor/vehicle_box_iou_by_w.csv/.json` | Hasil box per W |
| `out/vehicle_height_anchor/vehicle_height_anchor.csv/.json` | Hasil rasio langsung |
| `out/suv-w-test/` | Mask, bbox, model, H/W kendaraan |
