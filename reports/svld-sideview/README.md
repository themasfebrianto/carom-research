# SVLD Side-View Vehicle: Mesh Anchor Test

**Tanggal:** 30 November 2026  
**Tujuan:** mencari kendaraan SVLD dengan pandangan **side/oblique** (bukan head-on) untuk menguji apakah mesh anchor 3D box bisa memulihkan `f` lebih baik daripada bus 000667 yang tegak lurus.

**Ringkasan:** scan 16.829 anotasi SVLD menemukan **hanya 4 kandidat Bus/Truck** dengan sudut pandang >30 derajat, dan semuanya **van putih yang sama** (`session0_center_000776-779`). Tidak ada bus side-view di SVLD. Pada van ini, f-only dengan pose GT **+3,37%**, bbox-ground **+3,30%**, vp-fixed GeoCalib+VP **+1,92%**, dan vp-box 3D mesh **+4,97%** - semuanya <5%. Bandingkan bus head-on: bbox-ground 16,25%, vp-fixed -53,24%, vp-box +52,25%. Side view memang membuat `f` teramati, tetapi combo kontak otomatis (`vp-contact`) masih gagal **+38,41%**.

![Mesh anchor side view](overlays/sideview_mesh_000776.jpg)

---

## 1. Pencarian kandidat

Metode: untuk setiap anotasi, ambil 4 sudut bawah box 3D, cari edge terpanjang (= panjang kendaraan L untuk Bus/Truck), lalu hitung sudut antara sumbu panjang itu dan sinar kamera-ke-objek.

- 0/180 derajat = head-on/rear (box panjang tersembunyi).
- 90 derajat = pure side.
- Filter: kelas Bus/Truck, sudut >30 derajat, bbox >5.000 px, jarak <70 m, tidak terpotong.

Hasil: **4 kandidat**, semuanya frame berurutan dari van putih yang sama. Sudut 30,5-31,9 derajat (rear-right quarter); sisi panjang terlihat, jadi cukup untuk memberi sinyal perspektif.

| ID | Kelas | View | Jarak | bbox | Dimensi anotasi |
|---|---|---:|---:|---|---|
| `session0_center_000776` | Truck | 31,9 deg | 42,8 m | 303 x 204 | 4,8 x 2,05 x 2,22 m |
| `session0_center_000777` | Truck | 31,5 deg | 43,2 m | 285 x 171 | 4,8 x 2,05 x 2,22 m |
| `session0_center_000778` | Truck | 30,9 deg | 44,0 m | 283 x 170 | 4,8 x 2,05 x 2,22 m |
| `session0_center_000779` | Truck | 30,5 deg | 44,5 m | 274 x 179 | 4,8 x 2,05 x 2,22 m |

Contact sheet: `bus_truck/sideview_sheet.jpg`.

**Catatan model:** van komersial putih; model pabrik belum diidentifikasi. Dimensi 4,8 x 2,05 x 2,22 m adalah **preset anotasi SVLD**, bukan hasil ukur. Kandidat ini dipakai untuk uji geometri side-view, bukan sebagai anchor fisik final.

---

## 2. Hasil f pada van side-view

Kamera GT van: `f=2878,13 px`. GeoCalib pada frame ini memberi `f=2834,76` (**-1,51%**), jauh lebih dekat daripada bus 000667 (-23,53%). Mask YOLO11n-seg, box 3D 4,8 x 2,05 x 2,22 m.

| Varian | f awal | f fit (px) | Error f | IoU |
|---|---:|---:|---:|---:|
| f-only, pose box GT | - | 2975,3 | **+3,37%** | 0,728 -> 0,740 |
| bbox-ground, f GT | - | 2973,1 | **+3,30%** | 0,634 -> 0,663 |
| vp-fixed: GeoCalib f0 + VP + kontak di f0 | 2834,8 | 2933,3 | **+1,92%** | 0,643 -> 0,647 |
| vp-box: f + X + Y + yaw | 2834,8 | 3021,1 | **+4,97%** | 0,546 -> 0,905 |
| vp-contact: VP pose per f, yaw=0, kontak | - | 3983,7 | **+38,41%** | 0,633 -> 0,678 |

**Bacaan:**

- **Side view memberi kurva f yang punya puncak.** f-only dan bbox-ground sama-sama ~3,3%; vp-fixed 1,9%; vp-box 5,0%. Ini berbeda dari bus head-on yang bbox-ground 16,25% dan combo 43-53%.
- **vp-box paling menarik secara visual:** IoU 0,905, box menempel ke van, f error 5,0%. Box 3D mesh benar-benar "mengunci" siluet karena sisi panjang terlihat.
- **vp-fixed juga <2%** karena GeoCalib f0 van hanya -1,51%; VP pose pada f0 cukup dekat.
- **vp-contact masih gagal +38,4%.** Side view saja tidak cukup kalau X/Y dikunci dari satu titik kontak bbox dan yaw dipaku 0. Kontak/yaw tetap harus benar; side view membantu f hanya setelah pose cukup terkunci.
- **Perbandingan bus 000667 (head-on):** bbox-ground 16,25%, vp-fixed -53,24%, vp-box +52,25%. Perbedaan utamanya geometri view, bukan solver.

---

## 3. Batas dan langkah berikutnya

- Dimensi van masih **preset anotasi**, bukan pabrik; model belum pasti.
- 4 frame adalah **kendaraan yang sama**, bukan 4 instance independen.
- Uji ini memakai pose box GT untuk f-only/bbox-ground; vp-fixed/vp-box memakai GeoCalib+VP.
- Langkah berikutnya: identifikasi model van (HiAce/L300 class?) dan cari dimensi pabrik; ulangi dengan 3-5 instance side-view independen; anotasi manual 5 titik/8 sudut untuk mengunci kontak/yaw.
- Untuk bus, cari frame **quarter view** yang memperlihatkan sisi panjang; kalau tidak ada, multi-frame/parallax atau lane width sebagai skala kedua.

---

## 4. Berkas

| Berkas | Isi |
|---|---|
| `bus_truck/candidates_sideview.csv` | 4 kandidat Bus/Truck side/oblique |
| `bus_truck/sideview_sheet.jpg` | Contact sheet 4 frame van |
| `overlays/sideview_mesh_000776.jpg` | 4 panel: GT pose, bbox-ground, vp-fixed, vp-box |
| `f_only.csv`, `summary_f_only.json` | f-only pose GT |
| `f_ground.csv`, `summary_ground.json` | bbox-ground |
| `f_vp_fixed.csv`, `summary_vp_fixed.json` | GeoCalib+VP, kontak f0 |
| `f_vp_box.csv`, `summary_vp_box.json` | 3D box f+X+Y+yaw |
| `f_vp_contact.csv`, `summary_vp_contact.json` | VP pose per f + kontak (gagal) |
| `geocalib_000776.json` | GeoCalib frame van |
| `../../scripts/svld_find_sideview.py` | Scan kandidat side-view |
| `../../scripts/svld_sideview_overlay.py` | Overlay mesh van |
| `../../scripts/svld_f_test_fit.py` | Fitter f; `--csv`, `--masks`, `--geo` |

Reproduksi:

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"

# scan kandidat
& $py scripts\svld_find_sideview.py --classes Bus,Truck `
  --min-side 30 --min-area 5000 --top 40 `
  --out reports\svld-sideview\bus_truck

# mask YOLO (env ultralytics)
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\svld_f_test_export_masks.py `
  --csv reports\svld-sideview\bus_truck\candidates_sideview.csv `
  --out out\svld_f_test\sideview

# f-only / ground / vp-fixed / vp-box
& $py scripts\svld_f_test_fit.py `
  --csv reports\svld-sideview\bus_truck\candidates_sideview.csv `
  --masks out\svld_f_test\sideview\masks `
  --ids session0_center_000776 --dims 4.8,2.05,2.22 `
  --out out\svld_f_test\sideview_f_only
& $py scripts\svld_f_test_fit.py `
  --csv reports\svld-sideview\bus_truck\candidates_sideview.csv `
  --masks out\svld_f_test\sideview\masks `
  --ids session0_center_000776 --dims 4.8,2.05,2.22 --ground-pose `
  --out out\svld_f_test\sideview_ground
& $py scripts\svld_f_test_fit.py `
  --csv reports\svld-sideview\bus_truck\candidates_sideview.csv `
  --masks out\svld_f_test\sideview\masks `
  --geo out\svld_f_test\sideview\geocalib_results.csv `
  --ids session0_center_000776 --dims 4.8,2.05,2.22 --vp-fixed `
  --out out\svld_f_test\sideview_vp_fixed
& $py scripts\svld_f_test_fit.py `
  --csv reports\svld-sideview\bus_truck\candidates_sideview.csv `
  --masks out\svld_f_test\sideview\masks `
  --geo out\svld_f_test\sideview\geocalib_results.csv `
  --ids session0_center_000776 --dims 4.8,2.05,2.22 --vp-box `
  --out out\svld_f_test\sideview_vp_box
```
