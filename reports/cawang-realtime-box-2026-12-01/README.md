# Cawang: Realtime Box Homography dengan Dash Fit Terkonfirmasi

**Tanggal:** 1 Desember 2026  
**Tujuan:** menjalankan overlay box 3D + bird's-eye view (BEV) secara per-frame pada video Cawang, memakai dash fit yang sudah terkonfirmasi, lalu menilai apakah jalur ini bisa dipakai untuk pengukuran.

---

## 1. Kalibrasi yang dipakai

Dash fit Cawang (referensi yang sudah divalidasi kontainer 20 ft):

| Parameter | Nilai |
|---|---:|
| `f` | 1082,58 px |
| `pitch` | 2,432° |
| `yaw` | 0,271° |
| `h` | 8,876 m |
| `cx, cy` | 640, 360 |
| `roll` | 0° (dash fit tidak mengestimasi roll) |
| Resolusi | 1280×720 |

`H` dibentuk dari pose ini; `H⁻¹` dipakai untuk BEV dan footprint box.

---

## 2. Yang dijalankan

`scripts/cawang_realtime_box.py`:

1. Baca video Cawang (25 fps, 1280×720).
2. Setiap `stride` frame: YOLO-seg → mask kendaraan → tangent hull.
3. Gambar 8 sudut box 3D di citra + grid jalan dari `H`.
4. Gambar BEV dari `H⁻¹`, lalu footprint box di atasnya.
5. Tulis MP4; `--show` membuka jendela realtime.

Di LearnPinhole, mode `deteksi` memakai `models/yolo26s-seg.pt`
(`backend/app/segmentation.py`, `DEFAULT_WEIGHTS`) pada `imgsz=1280`, lalu
`/api/tangent-box` membentuk box 3D. Skrip Cawang ini default ke
`yolo11n-seg.pt` untuk kecepatan; `--model` bisa diarahkan ke
`D:\Kerjaan\LearnPinhole\models\yolo26s-seg.pt` atau
`out/keypoint/yolo26n-seg.pt`.

Perintah utama:

```powershell
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\cawang_realtime_box.py `
  --start 5 --duration 10 --stride 4 --imgsz 960 `
  --out out\cawang-realtime\cawang_box_homography.mp4
```

Contoh fokus satu kendaraan (seed bbox di frame awal):

```powershell
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\cawang_realtime_box.py `
  --start 1 --duration 2.5 --stride 2 --imgsz 960 `
  --seed-bbox 771,516,857,633 `
  --out out\cawang-realtime\cawang_bluevan_2s.mp4
```

Output:

| Berkas | Isi |
|---|---|
| `out/cawang-realtime/cawang_box_homography.mp4` | 10 s, kamera + BEV, fokus otomatis |
| `out/cawang-realtime/cawang_bluevan_2s.mp4` | 2,5 s, seed ke minivan biru |
| `out/cawang-realtime/preview.gif` | preview animasi |

Performa CPU: sekitar **1,3–1,8 fps** pada `imgsz=960`; bukan realtime 25 fps, tetapi cukup untuk demo per-frame/`--show`.

---

## 3. Hasil visual

- Box 3D duduk di bidang jalan; grid 5 m/10 m dan BEV konsisten dengan marka.
- BEV memakai `H⁻¹`: kendaraan yang sama muncul di posisi X/Y yang masuk akal terhadap lajur.
- Fokus kendaraan bisa lepas saat YOLO kehilangan mask (kendaraan keluar frame/tertutup); seed bbox hanya mengunci frame awal.

Contoh angka dari frame yang sama:

| Objek | Kondisi | L (m) | W (m) | H (m) | Depth | IoU | Catatan |
|---|---|---:|---:|---:|---:|---:|---|
| Minivan biru | front, ~30 m | 4,32 | 1,82 | 2,35 | 30,1 | 0,91 | L masuk akal; H +24% |
| SUV hitam | front, ~29 m | 3,18 | 2,06 | 1,56 | 29,1 | 0,90 | W +14%; L −26% |

Pola ini konsisten dengan batas metode: lebar cenderung lebih besar karena sisi/spion, dan panjang pendek saat sisi atau atap tidak terbaca.

### 3.1 YOLO11n vs YOLO26

Perbandingan pada frame Cawang yang sama (minivan biru, ~33,7 m):

| Model | W (m) | H (m) | L (m) | Catatan |
|---|---:|---:|---:|---|
| yolo11n-seg | 1,81 | — | — | deadzone, lebar saja |
| yolo26n-seg | 1,82 | 1,85 | 2,58 | valid, L tetap pendek |
| yolo26s-seg | 1,87 | 1,72 | 1,56 | mask lebih rapi, L makin pendek |

YOLO26 memperbaiki **kualitas mask** (lebih banyak fit valid, hull IoU lebih tinggi), tetapi tidak memperbaiki bias tangent hull. Bottleneck-nya tetap pandangan 3/4/off-axis, bukan model segmentasi. YOLO hanya memberi silhouette; box 3D dan L/W/H tetap ditentukan tangent hull.

---

## 4. Uji negatif yang penting: kontainer 20 ft

Kontainer 20 ft TEMA di `t=247` adalah objek known-size yang sudah dipakai untuk memvalidasi skala Cawang. Dengan mask container-only dan pose dash fit yang sama, tangent hull memberi:

| Dimensi | Tangent hull | Standar 20 ft | Error |
|---|---:|---:|---:|
| L | 7,871 m | 6,058 m | **+29,9%** |
| W | 2,873 m | 2,438 m | **+17,8%** |
| H | 3,351 m | 2,591 m | **+29,3%** |
| Depth | 29,66 m | — | — |
| Hull IoU | 0,949 | — | — |

Ini **bukan** kegagalan dash fit: mesh fitting pada kontainer yang sama memberi **L 6,046 m (−0,2%), W 2,437 m (−0,04%), IoU 0,972**. Artinya `H` benar; yang gagal adalah tangent hull saat objek dilihat dari samping/3/4. Metode ini memang berlisensi untuk kendaraan near-frontal (yaw <1,5°), bukan kontainer side-view.

---

## 5. Temuan

1. **Box homography jalan.** Dengan dash fit Cawang, proyeksi 8 sudut, grid jalan, dan BEV konsisten. Kalibrasi bukan bottleneck.
2. **Tangent hull belum layak untuk pengukuran Cawang.** Kamera Cawang melihat banyak kendaraan 3/4; lebar membesar dan panjang memendek. Kontainer 20 ft yang known-size pun meleset 18–30%.
3. **Fokus/tracking bukan masalah utama.** YOLO bisa kehilangan mask saat kendaraan keluar frame; ini masalah demo, bukan geometri.
4. **Untuk Cawang, pakai H untuk posisi/kedalaman/lajur, bukan untuk L/W/H final.** Dimensi tetap dari manual/spec, mesh fitting, atau objek known frontal.

---

## 6. Batas

- `imgsz=960`, YOLO11n-seg COCO; mask kendaraan Indonesia belum di-fine-tune.
- Satu video, satu siang; belum diuji malam/hujan.
- `roll=0`; dash fit tidak mengestimasi roll.
- Angka tangent hull adalah estimasi, bukan GT.
- `--show` membutuhkan desktop; jika tidak ada display, skrip lanjut headless.

---

## 7. Langkah berikutnya

1. Uji kontainer 20 ft **front-rear** (bukan side-view) jika ada frame lain; atau pakai mesh fitting yang sudah terbukti.
2. Uji kendaraan near-frontal di lajur tengah (rear view) pada 30–45 m; kandidat Cawang lebih sedikit daripada Pluit.
3. Jika tujuan adalah pengukuran otomatis, prioritaskan kamera dengan pandangan lebih frontal dan pitch rendah (Pluit), bukan Cawang.
