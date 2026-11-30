# SVLD f-Validation Pilot: f dari Mask + Known Box

**Tanggal:** 29 November 2026  
**Tujuan:** mengukur akurasi `f` dari mesh/box fitting pada SVLD-3D, yang punya **kamera GT** (f, phi, theta, h) dan anotasi box 3D.

---

## 1. Ringkasan

1. **f-only dengan pose box GT** (X/Y/yaw dari anotasi, dimensi GT): median |error f| **3,25%**, p90 **8,91%**, **15/24** lulus <5%, **23/24** lulus <10%, **23/24** lulus <20%.
2. **GeoCalib per image gagal di SVLD:** median **14,73%**, p90 **31,80%**, hanya **5/24** <5%. Mesh f pose GT mengoreksi ke **3,25%**, sekitar **10,2 poin persentase** lebih baik.
3. **Dengan pose realistis** (X/Y dari bbox bawah + bidang jalan, yaw GT, dimensi GT): median **6,31%**, p90 **20,46%**, **9/24** <5%, **15/24** <10%, **21/24** <20%.
4. **Kalau X/Y ikut bebas:** f+X+Y (yaw GT) median **10,08%**, p90 **19,33%**; f+X+Y+yaw median **10,38%**, p90 **21,90%**. f dan jarak/pose saling menukar.
5. **Bottleneck bukan solver f, tapi pose/ground contact.** Dengan pose GT, f ~3%; dengan bbox-ground, median ~6% tapi p90 ~20%; dengan pose bebas, ~10%.
6. **Bias sistematis negatif:** median signed f-only **-3,20%**, ground **-5,95%**. Mask YOLO body lebih kecil dari box GT (ground clearance/roda); box template juga kasar.
7. **`veh_size` SVLD adalah preset anotasi, bukan ukuran meteran.** Kamera f GT independen, jadi error f valid untuk geometri citra/pose, tetapi tetap kondisional pada dimensi box anotasi.
8. **Mengganti pose GT dengan median VP + bbox contact otomatis gagal:** `vp_contact` median **42,22%**, `vp_fixed` **22,62%**, p90 40-45%, hanya 4-8/24 <20%. f/VP/contact degenerasi; GeoCalib f0 error ikut masuk. 5 titik manual (body/lane/contact) tetap diperlukan.

---

## 2. Data dan protokol

**Data:** 24 kandidat `reports/svld-vehicle-ruler-2026-11-27/candidates.csv` (Car/Bus/Truck, 5 scene), 24 mask YOLO11n-seg.  
**GT:** kamera `f, phi, theta, h` dari XML kalibrasi SVLD; box `L/W/H`, `vertex2d`, `vertex3d`, `bbox2d` dari XML anotasi.  
**Mask:** YOLO11n-seg; bbox IoU deteksi 0,70-0,97; mask crop 256x256.

| Varian | Pose objek | f | Yang diuji |
|---|---|---|---|
| `f_only` | X/Y/yaw dari box GT | bebas | batas atas: skala mask+box dengan pose diketahui |
| `ground` | X/Y dari bbox bawah + bidang jalan; yaw GT | bebas | pose realistis dari bbox/road |
| `yawfixed` | X/Y bebas; yaw GT | bebas | pose sebagian |
| `posefree` | X/Y/yaw bebas | bebas | pose penuh dari mask |

Semua varian memakai `L/W/H` GT, kamera `phi/theta/h` GT, box bottom di jalan (`Z=0`), dan objektif IoU siluet box vs mask.

---

## 3. Hasil

| Varian | Median abs f | p90 abs f | Maks | <5% | <10% | <20% |
|---|---:|---:|---:|---:|---:|---:|
| **f_only (pose GT)** | **3,25%** | **8,91%** | 22,35% | **15/24** | **23/24** | **23/24** |
| ground (bbox+road) | 6,31% | 20,46% | 35,29% | 9/24 | 15/24 | 21/24 |
| yawfixed (f+X+Y) | 10,08% | 19,33% | 29,10% | 5/24 | 12/24 | 22/24 |
| posefree (f+X+Y+yaw) | 10,38% | 21,90% | 23,23% | 2/24 | 12/24 | 19/24 |

### 3.1 Per kelas, f-only

| Kelas | n | Median signed f |
|---|---:|---:|
| Car | 18 | -2,58% |
| Bus | 2 | -2,31% |
| Truck | 4 | **-7,37%** |

Truk paling bias: box/truk lebih panjang/tinggi, mask body tidak mencakup ground clearance, dan sudut pandang.

### 3.2 Per kelas, ground

| Kelas | n | Median signed f |
|---|---:|---:|
| Car | 18 | -3,95% |
| Bus | 2 | -11,96% |
| Truck | 4 | **-22,51%** |

Bbox bawah + bidang jalan tidak cukup untuk truk/bus: kontak/ground point dari bbox bawah bias, dan f menyerap bias itu.

### 3.3 Outlier

- `s0r_car_008012`: f-only +22,35%; mask terpotong tepi frame, IoU f_gt 0,748.
- `s0c_truck_000630`: ground -35,29%; bbox/ground truk tidak akurat.
- `s0r_car_006645`: f-only -8,35%; sudut 13,3 deg (oblique), mask IoU 0,50.

### 3.4 GeoCalib baseline vs mesh f

GeoCalib dijalankan per citra pada 24 kandidat yang sama; f GT tetap independen.

| Sumber f | Median abs | p90 abs | Maks | <5% | <10% | <20% |
|---|---:|---:|---:|---:|---:|---:|
| GeoCalib per image | **14,73%** | 31,80% | 56,84% | 5/24 | 8/24 | 16/24 |
| Mesh f, pose GT | **3,25%** | 8,91% | 22,35% | 15/24 | 23/24 | 23/24 |
| Mesh f, bbox-ground | 6,31% | 20,46% | 35,29% | 9/24 | 15/24 | 21/24 |

- **GeoCalib f pada SVLD buruk:** median 14,73%, p90 31,80%; hanya 5/24 <5% dan 8/24 <10%. Ini konsisten dengan temuan repo: GeoCalib tidak reliabel di SVLD.
- **Mesh f (pose GT) mengoreksi ~10,2 poin persentase:** median 14,73% -> 3,25%; 23/24 <20%, 23/24 <10%.
- **Tapi mesh f pose GT memakai pose oracle.** Dengan pose bbox-ground, median 6,31%, p90 20,46%, 21/24 <20%. Jadi koreksi f nyata, tetapi akurasi deployable dibatasi pose/ground contact.
- **GeoCalib + VP end-to-end belum diuji penuh di pilot 24 ini:** pilot ini memakai kamera `phi/theta/h` GT untuk mesh, bukan pose dari VP. Langkah berikutnya adalah mengganti pose GT dengan VP + kontak, lalu ulangi. **Update 30 Nov:** combo penuh sudah diuji pada anchor Higer `0cam_bus_000667` (VP pose + GeoCalib f0 + box 3D L/W/H pabrik): `vp_contact` +43,89%, `vp_fixed` -53,24%, `vp_box_contact` +47,96%, `vp_box` +52,25%; sweep f dengan box pose bebas naik monoton, f-jarak degenerasi. Detail: `../svld-anchor-higer/README.md`.

### 3.5 Ganti pose GT: median VP + bbox contact (gagal)

Dua varian otomatis, tanpa pose box GT:

| Varian | Kamera | Kontak | f | Median abs | p90 | <5% | <20% |
|---|---|---|---|---|---:|---:|---:|
| `vp_contact` | VP pose dihitung ulang tiap f | bbox bottom per f | grid 0,55-1,45 f_gt | **42,22%** | 44,80% | 2/24 | 4/24 |
| `vp_fixed` | VP pose pada GeoCalib f0 | bbox bottom pada f0 | grid 0,40-2,50 f0 | **22,62%** | 40,47% | 4/24 | 8/24 |

- **`vp_contact` gagal total:** f hampir selalu mentok di batas atas +44%; IoU hanya naik tipis. Kamera pose, kontak, dan f saling menukar; tidak ada jaminan box menempel ke kendaraan yang sama.
- **`vp_fixed` juga gagal:** pose dari VP pada GeoCalib f0; kalau f0 meleset 30-57% (0cam), pose/VP ikut salah dan f tidak bisa pulih. Hanya kasus dengan f0 dekat (s0c car) yang <5%.
- **Penyebab:** (a) GeoCalib f0 SVLD median 14,73%, p90 31,80%; (b) VP pose bergantung pada f, jadi f dan pose tidak terpisah; (c) bbox bottom bukan kontak ban; (d) box template vs mask body.
- **Kesimpulan:** median VP + bbox contact otomatis **belum bisa menggantikan pose GT**. 5 titik manual (body-L/R, lane-L/R, contact) + lebar lajur per scene adalah anchor yang diperlukan. Lane detector otomatis gagal (3/22 <10%); manual annotation tetap jalan.

---

## 4. Interpretasi

1. **Dengan pose GT, f dari mask+box bagus:** median 3,25%, p90 8,91%. Ini bukti bahwa geometri f dapat dipulihkan dari siluet jika pose/dimensi diketahui. Angka ini sejalan dengan container Cawang (3,77%).
2. **Pose adalah bottleneck.** Begitu X/Y/yaw dilepas, f bergeser 2-3x lebih jauh (median ~10%). Untuk deployment, ground contact/VP harus dikunci; mask saja tidak cukup.
3. **Bias negatif sistematis.** YOLO mask adalah body, bukan box penuh (ground clearance/roda). f-only signed -3,2%, ground -5,95%; koreksi bias atau template body (bukan box) bisa memperbaiki.
4. **Gate 20% vs 5%.** f-only 23/24 <20% (p90 8,91%), ground 21/24 <20% (p90 20,46%). Kalau gate-nya 20%, hampir semua lulus, tetapi p90 ground tepat di batas dan truk bias -22%; **bukan klaim 20% yang bersih**. Gate 5% hanya 15/24 (pose GT) atau 9/24 (ground).
5. **SVLD bukan GT dimensi fisik.** `veh_size` preset anotasi; kamera f GT independen. Error f valid sebagai uji geometri/pose, bukan validasi dimensi kendaraan.
6. **GeoCalib baseline:** median 14,73% (p90 31,80%), jadi GeoCalib sendiri tidak layak untuk f di SVLD. Mesh f pose GT 3,25% menunjukkan koreksi besar; tetapi pipeline deployable harus mengganti pose GT dengan VP + kontak. Dengan bbox-ground, f 6,31% median (p90 20,46%).
7. **Pose otomatis belum cukup:** median VP + bbox contact (tanpa pose GT) memberi 22,62-42,22% median, p90 40-45%. f dan pose/VP saling menukar; kontak bbox bukan kontak ban. Jalur yang realistis adalah anotasi manual 5 titik + lebar lajur per scene, lalu fit f.

---

## 5. Batas

- 24 kandidat, bukan populasi; beberapa mask terpotong/oblique.
- `f_only` memakai pose box GT sebagai oracle; bukan pipeline deployable.
- `ground` memakai bbox bawah GT + bidang jalan; bbox bottom bukan kontak ban yang presisi.
- Mask YOLO11n-seg, bukan mask GT; body vs box.
- `veh_size` preset; tinggi/lebar aktual kendaraan bisa berbeda.
- Kamera `phi/theta/h` GT; belum memakai GeoCalib+VP di pilot ini.
- Satu frame per kendaraan; belum multi-frame.

---

## 6. Langkah berikutnya

1. **Kunci pose dengan 5 titik manual** (body L/R, lane L/R, contact) + lebar lajur per scene, lalu fit f; target median <5%, p90 <10%. Otomatis (VP + bbox contact) sudah dicoba dan gagal: 22-42% median.
2. **Ulangi dengan GeoCalib f0 + median VP setelah pose manual**; ukur error f end-to-end, jangan campur dengan error pose otomatis.
3. **Perbaiki template:** body/roof/wheel, bukan box; atau edge-based mesh fitting untuk mengurangi bias body-vs-box.
4. **100 citra / per kelas**, exclude mask truncated/oblique ekstrem; laporkan median/p90 per kelas.
5. **Bandingkan dengan batas atas PnP 8 vertex GT** (f ~0,01%) dan baseline GeoCalib.

---

## 7. Berkas

| Berkas | Isi |
|---|---|
| `f_only_results.csv`, `f_only_summary.json` | f-only, pose GT |
| `ground_results.csv`, `ground_summary.json` | X/Y bbox-ground |
| `yawfixed_results.csv`, `yawfixed_summary.json` | f+X+Y, yaw GT |
| `posefree_results.csv`, `posefree_summary.json` | f+X+Y+yaw |
| `geocalib_results.csv` | GeoCalib per image (f, pitch, roll, uncertainty) |
| `geocalib_compare.csv`, `geocalib_compare_summary.json` | GeoCalib vs mesh f vs GT |
| `vp_contact_results.csv`, `vp_contact_summary.json` | Median VP + bbox contact (gagal) |
| `vp_fixed_results.csv`, `vp_fixed_summary.json` | VP pose pada GeoCalib f0 (gagal) |
| `masks_meta.json` | 24 deteksi YOLO + bbox IoU |
| `../../scripts/svld_f_test_export_masks.py` | Export mask YOLO |
| `../../scripts/svld_f_test_fit.py` | Fit f / pose variants |
| `../../scripts/svld_f_test_geocalib.py` | GeoCalib batch + compare |

Reproduksi:

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"

# mask YOLO (env ultralytics)
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\svld_f_test_export_masks.py

# f-only (pose GT)
& $py scripts\svld_f_test_fit.py --out out\svld_f_test\f_only

# ground pose (bbox+road)
& $py scripts\svld_f_test_fit.py --ground-pose --out out\svld_f_test\ground

# pose variants
& $py scripts\svld_f_test_fit.py --fix-yaw
& $py scripts\svld_f_test_fit.py --pose-free

# GeoCalib baseline + compare
& $py scripts\svld_f_test_geocalib.py

# Ganti pose GT: median VP + bbox contact (gagal)
& $py scripts\svld_f_test_fit.py --vp-contact --out out\svld_f_test\vp_contact
& $py scripts\svld_f_test_fit.py --vp-fixed --out out\svld_f_test\vp_fixed_wide
```
