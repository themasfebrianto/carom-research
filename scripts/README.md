# Skrip Validasi

Semua skrip di folder ini adalah alat Fase 1–2, bukan pipeline produksi.

## Environment

| Kebutuhan | Env |
|---|---|
| GeoCalib, torch CPU | `C:\Users\omega\AppData\Local\Temp\opencode\geoenv` |
| parsing, metrik, plot, fitting | `C:\Users\omega\AppData\Local\Temp\opencode\cctv-eval` |
| YOLO-seg / YOLO-pose | `C:\Users\omega\AppData\Local\Temp\opencode\vehicle-kp` |
| Grounding DINO + SAM 2 | `C:\Users\omega\AppData\Local\Temp\opencode\grounded-sam2` |
| ffmpeg | sistem |

Cara membuat ulang environment dan mengunduh bobot: `reports/external-setup.md`.

## Urutan pakai

### 1. Verifikasi parser tanpa data

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\cctv-eval\Scripts\python.exe" `
  scripts\i24_parse.py --self-test
```

Harus keluar:

```text
3x4: OK  f=1000.000  pitch=10.000  h=8.000
4x3: OK  f=1000.000  pitch=10.000  h=8.000
```

### 2. Parse kalibrasi I24-3D

```powershell
py scripts\i24_parse.py `
  --hg I24-3D\data\hg\scene1_hg.json `
  --out out\i24\calib_gt_scene1.json
```

Struktur nyata file adalah `{"EB": {kamera: ...}, "WB": {kamera: ...}}`; parser menangani bentuk itu dan bentuk flat. Keluaran default berisi `ground_rms_px`, `ground_max_px`, `horizon_line`, `curve`, `vps`, dan `P_z_scale` per arah/kamera.

**Penting:** `P[:,2]` adalah kolom VP vertikal dengan skala arbitrer (`* 0.01`) yang disesuaikan `scale_Z()`. RQ(`P`) **bukan** intrinsik fisik; karena itu `fx/fy/...` tidak ditulis secara default. Untuk diagnostik lama, tambah `--legacy-rq` (hasilnya diberi `rq_warning`). Detail: `../reports/i24-3d-kalibrasi/README.md`.

### 3. Ekstrak frame

```powershell
py scripts\i24_frames.py I24-3D\video\scene1 `
  --out out\i24\frames\scene1 --times 10 30 50 `
  --scale 1920:1080
```

Nama file mengikuti prefix folder; kamera `p1c1` akan terbaca oleh evaluator. Gunakan `--scale 1920:1080` agar `f` GeoCalib sebanding dengan `P`/`H` I24-3D yang ber-referensi 1080p; tanpa `--scale`, frame keluar 4K dan `f` harus dikali 2.

### 4. Jalankan GeoCalib

```powershell
$GEO="C:\Users\omega\AppData\Local\Temp\opencode\geoenv"
& "$GEO\Scripts\python.exe" scripts\geocalib_batch.py `
  out\i24\frames\scene1\*.png `
  --out out\i24\geocalib_scene1.json
```

Untuk batch besar, berikan daftar file eksplisit; wildcard PowerShell bisa terlalu panjang.

### 5. Bandingkan dengan ground truth

```powershell
py scripts\eval_i24_calib.py `
  --geo out\i24\geocalib_scene1.json `
  --gt out\i24\calib_gt_scene1.json `
  --direction EB `
  --out out\i24\calib_eval_scene1.csv
```

Keluaran: CSV per frame + ringkasan median/p90/max dan status gerbang. Karena `hg` tidak memberi `f` fisik, semua baris akan berstatus **`NO_F_GT`**; `--legacy-rq` hanya menaruh blok diagnostik di `legacy_rq`, bukan `fx` top-level. Jangan menafsirkan `NO_F_GT` sebagai lulus/gagal; itu berarti GT `f` tidak tersedia.

Untuk uji pilot I24-3D yang sudah dijalankan (GT pitch dari horizon `H`, GeoCalib single + multi-frame):

```powershell
py scripts\i24_pilot_summary.py --out out\i24\i24_pilot_summary.csv
```

### 6. Inventaris SVLD-3D

```powershell
py scripts\parse_svld.py `
  --root data\svld\TESTDATA2021\TESTDATA2021 `
  --out out\svld
```

Keluaran: `objects.csv` (satu baris per objek) + `summary.json`.
Test set: 2.237 citra, 8.142 objek, 7.396 Car / 745 Bus / **1 Truck**. Jangan pakai SVLD-3D untuk klaim truk; gunakan I24-3D atau RoScenes.

Kalibrasi SVLD: `f` (px), `fi` = pitch (rad), `theta` = yaw (rad), `h` (mm). Jangan menukar `fi` dan `theta`.

### 7. Verifikasi kalibrasi SVLD

```powershell
py scripts\svld_reproj_check.py `
  --root data\svld\TESTDATA2021\TESTDATA2021 `
  --out out\svld
```

Keluaran: `reproj_objects.csv`, `reproj_summary.json`.
Hasil: 8.142 objek, median RMS 0,74 px, maksimum 1,08 px, 0 objek >2 px.
Kalibrasi SVLD konsisten; GeoCalib hanya lulus 1/5 scene, jadi jangan pakai GeoCalib untuk SVLD.

### 8. Fit dimensi SVLD

```powershell
# test set: Car/Bus
py scripts\svld_fit_dims.py `
  --root data\svld\TESTDATA2021\TESTDATA2021 `
  --out out\svld --n 50 --seed 42

# trainval: truk dan bus
py scripts\svld_fit_dims.py `
  --root "SVLD-3D-TRAINVAL-SCENE-A-C\DATA2021" `
  --out out\svld_trainval\fit_truck120 --n 120 --classes Truck --seed 42
py scripts\svld_fit_dims.py `
  --root "SVLD-3D-TRAINVAL-SCENE-D\DATA2021" `
  --out out\svld_trainval\fit_bus_d120 --n 120 --classes Bus --seed 42
```

Keluaran: `fit_dims.csv`, `fit_dims_summary.json`.
Input: 8 sudut 2D GT (`vertex2d`) + kalibrasi XML; fit 6 parameter (X, Y, yaw, L, W, H).
`--classes` membatasi/menambah kelas (default semua yang ada: Car, Bus, Truck); stratifikasi jarak memakai bin 0–35, 35–65, 65–2000 m.

Hasil test 50 objek: MAPE 0,36%, RMS 0,35 px. Trainval pilot (120 Truck + 174 Bus): MAPE median 0,20–0,32%, RMS 0,34–0,39 px; panjang memburuk >100 m. **Peringatan:** `veh_size` SVLD adalah preset, jadi ini uji self-consistency geometri, bukan akurasi fisik. Detail: `../reports/svld-trainval/README.md`.

### 9. Analisis sensitivitas noise

```powershell
py scripts\svld_sensitivity.py `
  --root data\svld\TESTDATA2021\TESTDATA2021 `
  --out out\svld --n 50 --reps 20 --sigmas 0 0.5 1 2 3 5
```

Keluaran: `sensitivity.csv`, `sensitivity_summary.json`.
Hasil: 3 px → MAPE 2,79%, 1,7% gagal; 5 px → 63,2% gagal. Target keypoint ≤3 px.

### 10. Subset sudut

```powershell
py scripts\svld_subsets.py `
  --root data\svld\TESTDATA2021\TESTDATA2021 `
  --out out\svld --n 50 --seed 42
```

Keluaran: `subsets.csv`, `subsets_summary.json`.
Hasil: 4 kontak tanah + 1 atap (5 titik) → MAPE 0,48%, 0 gagal; 8 titik → 0,36%.

### 11. Detectability keypoint SVLD

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\vehicle-kp\Scripts\python.exe" `
  scripts\svld_kp_detectability.py `
  --root data\svld\TESTDATA2021\TESTDATA2021 `
  --weights out\keypoint\hf\weights.pt --out out\keypoint
```

Hasil 20 citra: match 56,9%; 5/5 di antara semua GT 36,1% (Car 44,1%, Bus 0%).
Model `vehicle-keypoints` tidak siap untuk bus; zero-shot tidak cukup.

### 12. Mask-based fitting

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\vehicle-kp\Scripts\python.exe" `
  scripts\svld_mask_fit.py `
  --root data\svld\TESTDATA2021\TESTDATA2021 `
  --weights out\keypoint\yolo11n-seg.pt --out out\keypoint --n 20 --imgsz 1280
```

Hasil 21 objek: MAPE 12,19%; W 7,11%, H 7,55%, L 21,92%; mask IoU 0,796.
W/H layak screening; panjang belum. Mask body tidak memuat kontak ban.

### 13. Segmentasi kontainer-only

Grounded SAM 2 dengan box prompt yang hanya mencakup kontainer. Prompt teks saja (`"shipping container."`) mendeteksi box yang ikut mencakup kabin; karena itu box prompt manual dipakai bila kabin harus dipisahkan.

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\grounded-sam2\Scripts\python.exe" `
  scripts\grounded_sam2_container.py `
  --image out\timepass\t247.jpg --box "255,475,405,645" --out out\timepass\gsam2_20ft
```

Keluaran: `container_mask_0.npy`, `container_mask_0.png`, `grounded_sam2_container.jpg`.
Mask 20 ft TEMA: 21.907 px; 0 piksel hijau (kabin) di dalam mask.

### 14. Fit 3D box ke kontainer

Tinggi kontainer dipaku ke standar ISO: 2,591 m (standar) atau 2,896 m (high cube).

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\cctv-eval\Scripts\python.exe" `
  scripts\cawang_container_fit.py `
  --image out\timepass\t247.jpg `
  --mask out\timepass\gsam2_20ft\container_mask_0.npy `
  --box "230,450,430,680" --height 2.591 --out out\timepass\container20
```

Keluaran: `container_fit.json` dan `container_fit_overlay.jpg`.
Hasil 20 ft TEMA: $L=6{,}046$ m vs 6,058 m (−0,2%), $W=2{,}437$ m, IoU 0,972.

### 15. Anchor container Cawang

```powershell
py scripts\cawang_container_anchor.py --out out\timepass\anchor
```

Menggabungkan hasil 20 ft TEMA (SAM2) dan 40 ft SINKOR (GrabCut). Hasil: 20 ft **6,046 m (-0,2%)**; 40 ft GrabCut **12,45 m (+2,1% vs 40 ft)** tetapi W bias dan tipe 40/45 ft belum pasti. 20 ft memvalidasi skala 3,6 m **di Cawang**; lokasi lain tetap perlu ukur. Detail: `../reports/cawang-container-anchor/README.md`.

### 16. Pengukuran kendaraan Cawang end-to-end

`scripts\cawang_measure_frame.py` (single frame) dan `scripts\cawang_measure.py` (video) menggabungkan dash fit Cawang, YOLO26-seg, lower envelope, tangent hull, dan BEV.

Prinsip:

- **Panjang** dari lower envelope + back-projection H; hanya untuk side/3-4 view.
- **Lebar/tinggi** dari tangent hull hanya jika `hull_iou` cukup; jika tidak, prior kelas dengan flag.
- **Rear view** tidak diukur panjangnya.
- **BEV** near-bottom / far-top; kamera di bawah-tengah.
- **CSV/JSON** memuat sumber tiap dimensi dan `valid`/`fully_measured`.

Hasil 1 Desember 2026:

| Objek | L | Referensi | Error |
|---|---:|---:|---:|
| 20 ft TEMA container-only | 6,046 m | 6,058 m | -0,2% |
| 40 ft SINKOR whole truck | 14,795 m | ±14,6 m | +1,3% |
| SUV rear | tidak diukur | — | rear view |

Detail: `../reports/cawang-e2e-2026-12-01/README.md`.

### 16. Mencari `f` dari GeoCalib + VP + mesh

`scripts\mesh_fit\vp_template_fit.py` menempelkan template kotak 3D berukuran tetap. `--vp u,v` menurunkan pitch/yaw kamera dari median VP; `--free-f` membebaskan f; `--fix-delta` berarti template sejajar jalan. `scripts\mesh_fit\run_cawang_20ft.py` membaca output GeoCalib, menjalankan pipeline f, profil f, dan sensitivitas h.

```powershell
$env:PYTHONWARNINGS = "ignore"
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\calib_compare\run_geocalib.py out\timepass\t247.jpg `
  --weights pinhole --out out\mesh_fit\cawang_20ft\geocalib_t247.json

& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\mesh_fit\run_cawang_20ft.py --out out\mesh_fit\cawang_20ft
```

Hasil 20 ft TEMA: GeoCalib `f=989,4` (−8,61% vs dash) → mesh fitting dengan template ISO + VP + `delta=0` memberi **f=1111,4** (+2,66%) dengan h fixed. IoU naik **0,9573 → 0,9743**, Chamfer **2,22 → 1,51 px**. `delta` bebas memberi f=1145,6 (+5,82%) dengan IoU +0,0006: f dan yaw saling menukar, jadi VP `delta=0` penting. Joint f/h + prior `Z0=1,65–1,8 m` memberi **f=1118,5** (+3,31%), **h=8,861** (−0,17% vs dash). Namun profil Z0 1,55–1,90 memberi f **1110–1151** dengan IoU datar (0,9734–0,9748); Z0 saja belum cukup untuk memisahkan f/h/Z0. h profile 1D (puncak 8,876) memberi f=1111 (+2,66%) dan lebih stabil. **Multi-frame edge** (`run_multiframe_edge.py`) memakai mask SAM2 t247 + edge-only t247.5: **f=1123,4** (+3,77%), **h=8,784** (−1,03%), **Z0=1,703**; edge 0,75/0,91 px walau mask t247.5 hanya IoU 0,815. Edge-only kedua frame drift (f=1143,5, Z0=2,167), jadi mask t247 tetap anchor skala. Dash fit tetap referensi yang lebih kuat (L/W ISO −0,20%/−0,04%). Detail: `../reports/mesh-fit-vp/README.md`.

### 17. Validasi f di SVLD-3D

`svld_f_test_export_masks.py` mengekspor mask YOLO11n-seg untuk 24 kandidat vehicle-ruler. `svld_f_test_fit.py` memakai box GT (L/W/H) dan kamera GT (phi/theta/h), lalu memfit `f` ke mask:

```powershell
# mask YOLO (env ultralytics)
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\svld_f_test_export_masks.py

# f-only: pose box GT, f bebas
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\svld_f_test_fit.py --out out\svld_f_test\f_only

# pose realistis: X/Y dari bbox bawah + road
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\svld_f_test_fit.py --ground-pose --out out\svld_f_test\ground
```

Hasil 24 kendaraan: GeoCalib per image median **14,73%**, p90 **31,80%**, 5/24 <5%; f-only (pose GT) median **3,25%**, p90 **8,91%**, 15/24 <5% (koreksi ~10,2 pp); bbox-ground median **6,31%**, p90 **20,46%**, 9/24 <5%; pose-free/yawfixed ~10%. **Ganti pose GT dengan VP + bbox contact otomatis gagal:** `--vp-contact` 42,22% median, `--vp-fixed` 22,62%, p90 40-45%, 4-8/24 <20%. Bottleneck = pose/ground contact; 5 titik manual + lebar lajur per scene diperlukan. `veh_size` preset, kamera f GT independen. Detail: `../reports/svld-f-test/README.md`.

**Anchor kendaraan:** Higer KLQ6129GAHEVC5K (badge di `003368`; instance route 313 `0cam_bus_000667`), spesifikasi pabrik **12.000 × 2.550 × 3.120–3.485 mm** (dipakai 3.350) vs preset SVLD 12,6 × 2,75 × 2,8. Perintah:

```powershell
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --out out\svld_f_test\higer_anchor_factory

# Combo 3D box mesh: f+X+Y+yaw; lalu sweep f + box pose bebas
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --vp-box `
  --out out\svld_f_test\higer_combo_vp_box
& $py scripts\svld_vp_box_sweep.py
```

Hasil: f error **1,65%** dengan pose GT (preset 3,20%); bbox-ground **16,25%**. **Combo penuh GeoCalib + median VP + anchor gagal:** `--vp-contact` +43,89%, `--vp-fixed` -53,24%, `--vp-box-contact` +47,96%, `--vp-box` (3D mesh, f+X+Y+yaw) +52,25%. `svld_vp_box_sweep.py` menunjukkan IoU naik monoton 0,807 (f0) -> 0,891 (f=6500): **f-jarak degenerasi**, tidak ada optimum interior. L/W/H pabrik saja tidak cukup; pose/VP/kontak belum terpisah. 1 instance; manual 5 titik dan 3-5 instance belum. Detail: `../reports/svld-anchor-higer/README.md`.

**Side-view SVLD:** `svld_find_sideview.py` scan 16.829 anotasi; tidak ada bus side-view, hanya 4 frame van putih yang sama. `session0_center_000776` (view 31,9 deg, dimensi preset 4,8x2,05x2,22): f-only **3,37%**, bbox-ground **3,30%**, vp-fixed **1,92%**, vp-box **4,97%**; vp-contact **38,41%**. Perintah: `svld_find_sideview.py --classes Bus,Truck --min-side 30 --min-area 5000 --out reports\svld-sideview\bus_truck`, lalu `svld_f_test_fit.py --csv ... --masks ... --geo ... --ids session0_center_000776 --dims 4.8,2.05,2.22 --vp-box`. Overlay: `svld_sideview_overlay.py`. Detail: `../reports/svld-sideview/README.md`.

## Uji banding kalibrasi

Skrip di `scripts/calib_compare/` membandingkan GeoCalib, AnyCalib, VP, dan Cawang dengan anchor `w = 3,60 m`. Hasil dan batasannya ada di `reports/calib-compare/README.md`.

```powershell
python scripts\calib_compare\run_geocalib.py `
  frames\median2.png --out out\calib-compare\geocalib_median2.json
python scripts\calib_compare\run_anycalib.py `
  frames\median2.png --cam-id simple_pinhole `
  --out out\calib-compare\anycalib_simple_pinhole.json
node scripts\calib_compare\fit_compare.mjs
python scripts\calib_compare\make_summary.py
```

### Fusi `f` GeoCalib + AnyCalib (Cawang)

`fuse_focal.py` menggabungkan `f` kedua model; dash fit hanya dipakai sebagai referensi evaluasi. Uji 26 November 2026 memakai 8 median temporal Cawang:

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"
& $py scripts\calib_compare\fuse_focal.py `
  --geo-dir out\calib-compare\fusion `
  --any out\calib-compare\fusion\anycalib_all8.json `
  --any-gen out\calib-compare\fusion\anycalib_gen_all8.json `
  --geo-multi out\calib-compare\fusion\geocalib_multi_all8.json `
  --ref 1082.35 `
  --out-dir out\calib-compare\fusion\all8
```

Hasil: GeoCalib `-13,1%`, AnyCalib `+11,4%`, rata-rata 50/50 **MAE 1,58%**, maks 3,92%, **8/8 lulus 5%**. Bias berlawanan; ini spesifik Cawang. Detail: `../reports/calib-compare/fusion-2026-11-26.md`.

**Median VP + anchor `f` (27 Nov):** `scripts\calib_compare\cawang_median_vp_anchor.py` mendeteksi VP 8 frame, mengambil median VP `(651,48, 312,41)`, dan mengoreksi `f` per kamera. Hasil: `f` error median **0,88%** (anchor dash) / **1,44%** (anchor 50/50 buta); pose Δpitch **+0,052°**, Δyaw **+0,320°**; RMS fixed pose **1,37–1,44 px** vs dash **1,10–1,17 px**. GeoCalib mentah error `f` 12,9% tetapi tetap lulus gate pose 2° karena pitch Cawang rendah — gunakan gate `f` dan RMS. Detail: `../reports/calib-compare/median-vp-anchor-2026-11-27.md`.

## GeoCalib vs GT SVLD

Sampling 10 citra per scene per split (test + trainval) dan evaluasi f/pitch terhadap XML:

```powershell
py scripts\svld_geocalib_sample.py --per-scene 10 --out out\svld_geocalib

$GEO = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"
$files = Import-Csv out\svld_geocalib\manifest.csv | ForEach-Object { $_.source }
& $GEO scripts\geocalib_batch.py @files --out out\svld_geocalib\geocalib_single.json

foreach ($s in '0cam','1cam','session0_centre','session0_right','session6_right') {
  & $GEO scripts\calib_compare\run_geocalib_multi.py `
    "out\svld_geocalib\frames_multi\$s" `
    --out "out\svld_geocalib\geocalib_multi_$s.json"
}

py scripts\eval_svld_geocalib.py `
  --manifest out\svld_geocalib\manifest.csv `
  --single out\svld_geocalib\geocalib_single.json `
  --multi-dir out\svld_geocalib --out out\svld_geocalib
```

Hasil: **20/100 citra lulus** (hanya `session0_centre`); median Δf 14,9%, Δpitch 3,03°; multi-frame 1/5. Yaw dan `h` tidak diuji karena GeoCalib tidak mengestimasi keduanya. Detail: `../reports/svld-geocalib/README.md`.

## VP dan lebar lajur SVLD

```powershell
# VP dengan f GT (batas atas) dan f GeoCalib (realistis)
py scripts\svld_vp_eval.py --source gt  --out out\svld_vp
py scripts\svld_vp_eval.py --source geo --out out\svld_vp

# Lebar lajur dari posisi lateral kendaraan 3D
py scripts\svld_lane_width.py --out out\svld_vp --min-width-m 2.5

# Median VP per scene (kamera statis)
py scripts\svld_vp_scene_median.py --out out\svld_vp
```

Hasil: VP + `f` GT **95/100** lulus pitch/yaw <2° (median 0,20°/0,05°); median VP per scene **5/5** dengan f GT; VP + `f` GeoCalib **47/100** (2,46°/1,12°); GeoCalib saja 20/100. VP memberi **yaw**; `f` tetap bottleneck. Lebar lajur data-driven **2,7–3,56 m**, jadi 3,6 m bukan universal. Detail: `../reports/svld-vp/README.md`.

## Diagnosis kegagalan GeoCalib + garis VP

```powershell
py scripts\diagnose_svld_vp_failures.py --out out\svld_vp
```

Skrip membaca `vp_geo.csv`, `vp_gt.csv`, dan `manifest.csv`, lalu menulis
`diagnosis.csv` (100 baris), `diagnosis_summary.json`, dan tabel kegagalan.
Untuk setiap citra ia menghitung komponen error `f` vs VP, window `f` yang
masih memberi pose <2°, dan label `PASS` / `F_OUT` / `BOTH`.

Hasil 27 November 2026: **47/100 pass**; **48/53 gagal karena `f`**, **5/53**
outlier VP + `f`, **0 murni VP**. VP identik di 99/100 citra; dengan `f` GT
95/100. Bias `f` GeoCalib per kamera (GT/Geo): 0cam **1,92×**, 1cam **1,14×**,
session0_centre **1,01×**, session0_right **1,18×**, session6_right **1,31×**.
Scale per kamera + median VP **95/100**; affine + median VP **100/100** (oracle).
4 outlier VP 1cam (`v` +237..+342 vs normal −42) dan 1 outlier 0cam (6 inlier)
ditolak oleh gate `v < cy` / `inliers ≥ 8`. Detail:
`../reports/svld-vp-failure-2026-11-27/README.md`.

## AnyCalib dan fusion f SVLD

```powershell
$GEO = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"
foreach ($split in 'test','trainval') {
  foreach ($scene in '0cam','1cam','session0_centre','session0_right','session6_right') {
    & $GEO scripts\calib_compare\run_anycalib_batch.py `
      "out\svld_geocalib\frames\$split\$scene" `
      --model-id anycalib_pinhole --cam-id simple_pinhole `
      --out "out\svld_anycalib\${split}_${scene}.json"
  }
}
py scripts\eval_svld_anycalib.py --out out\svld_anycalib
py scripts\eval_svld_fusion.py --out out\svld_fusion
py scripts\eval_svld_focal_fusion.py --out out\svld_focal_fusion

# Prototipe f/h dari geometri lajur + lebar lajur
py scripts\svld_lane_fit.py --scene session0_right --out out\svld_lane_fit_right
py scripts\svld_lane_fit.py --scene session6_right --out out\svld_lane_fit_s6

# Dua VP ortogonal: VP jalan + VP vertikal otomatis
py scripts\svld_vertical_vp.py --scene 0cam --out out\svld_vertical_vp_0cam
py scripts\svld_vertical_vp.py --scene 1cam --out out\svld_vertical_vp_1cam

# GlobustVP (cvxpy + SCS)
py scripts\svld_globustvp.py --scene 0cam --limit 3 --k-mode gt `
  --min-length 60 --max-lines 40 --line-filter all --solver SCS --eps 1e-3 `
  --out out\svld_globustvp_0cam_all

# PerspectiveFields (CVPR 2023)
py scripts\svld_perspective_fields.py --limit 100 --batch 4 --out out\svld_perspective_fields

# Cek VP dari box kendaraan SVLD
py scripts\svld_vehicle_vp_check.py --limit 0

# 3D box PnP dari box GT SVLD
py scripts\svld_box_calib.py --manifest out\svld_geocalib\manifest.csv --out out\svld_box_calib
D:\Kerjaan\yolo3Dbbox\.venv\Scripts\python.exe scripts\svld_yolo3d_dims.py --n 20

# Tool reusable: 8 sudut 2D + 8 titik 3D world-space -> f/pitch/yaw/h
py scripts\box_pnp_calib.py --input box.json --width 1280 --height 720 --out box_result.json
py scripts\svld_box_calib_sensitivity.py --trials 3 --out out\svld_box_calib
py scripts\svld_box_calib_scene.py --per-scene 30 --trials 5 --out out\svld_box_calib
```

Hasil: AnyCalib **6/100** (median Δf 18,2%), GeoCalib 20/100; fusi buta 50/50 **17/100** (MAE 19,53% vs GeoCalib 19,35%), karena galat kedua model berkorelasi 0,929 dan biasnya searah. Setelah skala per kamera di-anchor dengan satu frame ber-`f`, ensemble memberi MAE **4,28%** dan **71/95** lulus sebagai **stabilitas relatif** (bukan `f` absolut). VP + Any **34/100**, VP + Geo **47/100**, VP + GT **95/100**. Lane fit identifiabel di sintetis, tetapi **0/45** nyata karena lane extraction/assignment. Vertical VP otomatis: 0cam **2/20** OK, 1cam 18/20 OK tetapi hanya **4/18** lulus; gravitasi GeoCalib + VP hanya `session0_centre`. GlobustVP: 0cam 2/3, 1cam 3/3, tetapi vertikal 24–35° / 0 inlier; tidak turnkey. Detail: `../reports/svld-calib-fusion/README.md`.

### Vehicle-ruler L1/L2 (SVLD)

Menguji apakah kendaraan dengan lebar pabrikan bisa menjadi anchor lebar lajur:

```text
w_lane = W_spec × L_px / V_px
```

`W_spec` = lebar bodi tanpa spion; `V_px` = lebar muka kendaraan di baris kontak; `L_px` = lebar lajur di baris yang sama.

```powershell
# Kandidat + crop bergrid
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\svld_vehicle_ruler.py candidates

# Cek pipeline dengan titik simulasi (bukan L1/L2 final)
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\svld_vehicle_ruler.py simulate
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\svld_vehicle_ruler.py eval --ann out\svld_vehicle_ruler\annotations_sim.csv

# Anotasi manual 5 titik + model/spec (OpenCV)
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\svld_vehicle_ruler.py annotate --ids 0cam_bus_000667,1cam_bus_002664

# Pilot otomatis bbox/mask/lane detector (butuh ultralytics)
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\svld_vehicle_ruler_auto.py --limit 24 --imgsz 1280

# Pilot tangent hull Dubska/Sochor (dari CCTV-ODOL)
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\svld_tangent_hull_pilot.py --limit 24 --imgsz 1280
```

Hasil: 24 kandidat; pipeline simulasi 24/24 (`eW` 0,37%, `ew` 0,34%). Pada citra nyata, bbox 2D **14,8%** dan YOLO mask **7,1%** lebih lebar dari muka kendaraan; formula konsisten **22/22 <5%** terhadap titik lajur yang sama, tetapi detektor lajur otomatis hanya **3/22 <10%** terhadap prior. **L1/L2 final menunggu anotasi manual.**

Tangent hull `body` memberi error width median **3,8%** (p90 12,1%), lebih baik dari bbox/mask tetapi belum universal: 0–3° median **2,6%** (p90 10,3%, 2 mask terpotong, beberapa deadzone), 3–6° 5,5%, 6–10° 3,3%, 10–15° 6,6%; `footprint` 21,6% dan tidak layak untuk bus/truk. Detail: `../reports/svld-vehicle-ruler-2026-11-27/README.md`.

## CCTV Bina Marga, street view, dan garis solid

Geolokasi CCTV dari KM + arah A/B dan centerline OSM:

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\cctv_geolocate.py `
  --cameras out\cctv-geolocate\source\cameras.json `
  --out out\cctv-geolocate
```

Cek cakupan KartaView (radius 300 m):

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\cctv_streetview_check.py `
  --cameras out\cctv-geolocate\cameras_dalam_kota.csv `
  --radius 300 --out out\cctv-geolocate
```

Matching CCTV ke panorama/citra street view:

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\cctv_streetview_match.py `
  --frame out\streetview-proto\frames\cawang_t60.png `
  --lat -6.245114 --lon 106.877589 --radius 300 `
  --matcher both --out out\streetview-proto
```

Deteksi garis solid dan fit dash + solid:

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\calib_compare\detect_solid_line.py `
  videos\frames\belmera_tm30_001.png `
  --color yellow --roi 450,250,640,720 --vmin 300 --vmax 715 `
  --out videos\frames\belmera_solid_yellow.json

node scripts\calib_compare\fit_dash_line.mjs `
  --frame belmera_solid `
  --dashes videos\frames\belmera_sel.json `
  --width 1280 --height 720 `
  --period 13 --dash-length 5 --lane-width 3.6 `
  --solid videos\frames\belmera_solid_yellow.json --solid-offset -1 `
  --out videos\frames\belmera_solid_fit `
  --fixed-f 989.113 --scan-f 700:950:10
```

Hasil: 258 kamera Bina Marga, 222 berkoordinat; Dalam Kota 26 kamera, offset existing vs OSM median 21,8 m. KartaView 26/26 usable, median 2,1 m, semua 2020 `PLANE`; panorama Cawang 2023 210 m, hanya ~25 SIFT/12 LoFTR. Dash + solid BELMERA memberi `f=811,55` (w=3,6 m), fixed `f=989,11` RMS 1,674 vs 0,320 dash-only; `w` dan standar dash tetap sistematis. Detail: `../reports/cctv-geolocation-2026-11-27/README.md` dan `../reports/cctv-solid-line-2026-11-27/README.md`.

Pipeline uji dash fit pada video CCTV (1 Des 2026):

```powershell
py scripts\calib_compare\video_median.py videos\pluit_km24_800_2026-08-10.mp4 `
  --start 300 --duration 30 --n 30 --out out\pluit_med_300.png

py scripts\calib_compare\detect_dashes.py out\pluit_med_300.png `
  --roi 550,380,1280,720 --thr 120 --out out\pluit_dashes.csv

py scripts\calib_compare\group_dashes.py out\pluit_dashes.csv out\pluit_med_300.png `
  --out out\pluit_groups.png

node scripts\calib_compare\fit_dash_line.mjs `
  --frame pluit_2lane --dashes reports\cctv-dash-test-2026-12-01\pluit_dashes.json `
  --width 1280 --height 720 --period 13 --dash-length 5 --lane-width 3.6 --lanes 2 `
  --out out\pluit_fit --scan-f 700:1400:50

py scripts\calib_compare\overlay_dash_fit.py `
  --image out\pluit_med_300.png --fit out\pluit_fit.json `
  --dashes reports\cctv-dash-test-2026-12-01\pluit_dashes.json --out out\pluit_overlay.png
```

`group_dashes.py` hanya alat bantu: pada Pluit ia bisa salah memasangkan garis; periksa overlay. Hasil 8 video: BELMERA B− `f=809,3`, PLUIT B− `f=1003,9` (2 garis dash), CIAWI KM55 C `f≈1300–1480`, 4 D, 1 E. Detail: `../reports/cctv-dash-test-2026-12-01/README.md`.

## Catatan teknis

- **`P` I24-3D ditulis 3×4** di file (README dataset menulis `[4,3]`); parser menerima keduanya.
- `P` dibangun dari `H_inv` + VP vertikal, bukan kalibrasi lab. Kolom-Z-nya diskalakan `* 0.01` lalu `scale_Z()`. **RQ(`P`) bukan intrinsik fisik**; jangan pakai `fx`/`height`/`pitch` dari RQ sebagai GT. Hasil data nyata: `f` EB vs WB berbeda median 7,1%, p90 24,6%.
- Ground RMS `H_inv` → `corr_pts` median 3,89 px, maks 9,36 px; 0/102 <1 px. `H` adalah model tracking di frame jalan yang diluruskan (`curve`), bukan homografi fotogrametri.
- Satuan I24-3D adalah kaki; konversi 0,3048 ke meter.
- Kamera I24-3D berada di 28–45 m dan menghadap ke bawah 17–75°; **bukan side-view**. GeoCalib meleset 9–65° pada data ini.
- **`veh_size` SVLD adalah preset, bukan pengukuran**: trainval 1.164/1.166 Bus `L=12,60 m`, 184 Truck `L=20,00 m`; test Bus `12,00/9,46 m`. Fit 8 sudut adalah self-consistency geometri, bukan akurasi fisik. Detail: `../reports/svld-trainval/README.md`.
- Jika frame 1080p dipakai, skala `f`, `cx`, `cy` dengan rasio lebar terhadap resolusi acuan `P`.
- GeoCalib memakai pitch negatif untuk menunduk; evaluator membandingkan magnitudo absolut.
- GeoCalib hanya mengestimasi `f`, pitch, dan roll; **yaw dan tinggi kamera tidak tersedia**, jadi jangan membandingkannya dengan GT SVLD. Roll SVLD juga tidak eksplisit.
- `vp_pose.pose_from_vp` memakai konvensi yang sama dengan model SVLD (`R = Rx(fi + π/2) Rz(theta)`), jadi pitch/yaw VP bisa dibandingkan langsung. VP hanya memberi **road-direction VP**; `f` harus dari sumber lain.
- **GeoCalib/AnyCalib bukan sumber f yang cukup** di SVLD: 20/100 dan 6/100. f harus dari kamera diketahui, dash fit + anchor, dua VP ortogonal, atau anotasi garis manual.
- Lane fit klasik (LSD/Hough) baru **0/45**; matematikanya identifiabel di sintetis, tetapi lane extraction/assignment adalah bottleneck. Detector lajur yang lebih baik atau anotasi manual diperlukan.
- Vertical VP otomatis (LSD + RANSAC) baru **0cam 2/20**, **1cam 4/18** lulus; sudut vs gravitasi 35–43°. Gravitasi GeoCalib hanya prior/consistency check, bukan sumber f. Perlu anotasi vertikal manual atau detektor Manhattan-world/NeurVPS.
- **GlobustVP** butuh MOSEK/GPU untuk performa paper; SCS CPU sering `optimal_inaccurate` dan memaksa 3 VP. Di SVLD, VP ketiga sering cross-product tanpa inlier; vertikal 24–35°. Bukan turnkey.
- **PerspectiveFields (CVPR 2023)** gagal di 4/5 scene SVLD: f rasio 0,33-0,95, VP vertikal 51-83 deg. Model punya prior vFoV ~30-33 deg dan tidak cocok untuk lensa tele 10-14 deg.
- **deep_vp (ICANN 2021)** adalah konsep vehicle-VP yang tepat, tetapi bobot pretrained ada di OneDrive login dan tidak ada mirror. Geometri VP dari box 50 px SVLD masih noise (median 1,7-20 deg).
- **3D box PnP** memakai 8 sudut box + dimensi: f 0,00-0,21% dengan box GT; sensitivitas 1 px + 3% dimensi + 0,3 m + 2 deg -> 1,86%. Butuh detektor 3D yang akurat; `yolo3Dbbox` lama meleset median H 20%, W 7%, L 15% (truk/bus lebih buruk).
- **Box lokal vs world-space**: `box_pnp_calib.py` memakai 8 titik 3D world-space dan akurat; `box_pnp_known_dims.py` hanya memakai dimensi + 8 sudut 2D dan **ambigu** (1cam/session0 bisa salah minimum). Detektor 3D harus memberi posisi/orientasi world-space, bukan hanya dimensi.
- **CenterLoc3D Colab**: notebook `notebooks/train_centerloc3d_colab.ipynb`; script `train_centerloc3d_colab.py` (AMP/checkpoint/resume), `make_centerloc3d_txt.py` (generate line, skip gambar hilang), `patch_centerloc3d.py` (NumPy 2/PyTorch 2). Smoke test CPU 1 iterasi sudah lolos; training penuh butuh GPU Colab.
- Lebar lajur SVLD dari marka dan dari posisi kendaraan berbeda hingga ~0,6 m; **jangan pakai 3,6 m sebagai GT**. Untuk skala absolut, ukur per lokasi.
- File JSON dari PowerShell bisa ber-BOM; skrip membaca dengan `utf-8-sig`.
- Jangan menjalankan GeoCalib dan parser dari env yang sama jika dependensi bentrok; keduanya dipisah.
