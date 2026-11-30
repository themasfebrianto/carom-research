# SVLD Anchor: Higer KLQ6129GAHEVC5K (Dimensi Pabrik)

**Tanggal:** 30 November 2026  
**Tujuan:** memakai satu kendaraan dengan model pasti + dimensi pabrik sebagai anchor skala, seperti container 20 ft di Cawang, lalu menguji f di SVLD.

**Ringkasan:** dimensi pabrik exact **12,0 x 2,55 x 3,35 m** memberi f error **1,65%** dengan pose box GT (preset SVLD 3,20%) dan **16,25%** dengan bbox-ground. Tetapi **combo penuh GeoCalib + median VP + anchor gagal: +43,89% (`vp_contact`), -53,24% (`vp_fixed`), +47,96% (`vp_box_contact`), +52,25% (`vp_box`)**. Sweep f dengan box 3D menunjukkan IoU naik monoton 0,807 (f0) -> 0,891 (f=6500): **tidak ada optimum interior, f dan jarak degenerasi**. Anchor dimensi benar, tetapi pose/VP/kontak belum terpisah.

---

## 1. Kendaraan yang dipilih

| Item | Nilai |
|---|---|
| Model | **Higer KLQ6129GAHEVC5K** (badge `KLQ6129GAHEVC` di `real_scene_cam0_003368`) |
| Instance uji | `0cam_bus_000667` (teal, route 313, terlihat penuh) |
| Alasan | Route 313 dan bodi sama dengan Higer 003368; 000667 tidak terpotong, 003368 bbox bawah terpotong |
| Panjang pabrik | **12,000 mm** |
| Lebar pabrik | **2,550 mm** |
| Tinggi pabrik | **3,120 / 3,250 / 3,350 / 3,430 / 3,485 mm** (tergantung AC/roof gas cylinder) |
| Wheelbase | 5,900 / 6,100 mm |
| Overhang | 2,630 / 3,470 mm atau 2,630 / 3,270 mm |
| Dimensi SVLD `veh_size` | 12,600 x 2,750 x 2,800 m |
| Selisih preset vs pabrik | L +5,0%; W +7,8%; H -16,4% (pakai 3,35) |

**Catatan model:** teks **HIGER / KLQ6129GAHEVC** terbaca pada bus putih `003368`; bus teal `000667` ada di route 313 yang sama dan bentuk bodi sama. Ini asumsi fleet/model yang perlu dikonfirmasi operator. Dimensi pabrik diambil dari halaman spesifikasi **KLQ6129GAHEVC5K** (buses.cn/product/12117.html dan xnyauto.com/bus/30587.html): panjang 12.000 mm, lebar 2.550 mm, tinggi 3.120-3.485 mm. Tinggi yang dipakai 3.350 mm (roof gas cylinder/AC); varian tinggi lain tidak mengubah f pada uji ini (lihat bawah).

---

## 2. Uji f

Mask YOLO11n-seg untuk `0cam_bus_000667`; kamera GT SVLD (f=3743,78; phi/theta/h GT); f difit ke mask dengan box diketahui. Pose box:

- **pose GT** (X/Y/yaw dari anotasi box) = batas atas terkontrol.
- **bbox-ground** (X/Y dari bbox bawah + bidang jalan) = pose realistis.

### 2.1 Combo GeoCalib + median VP + mesh anchor

Ini yang dimaksud "combo": orientasi kamera dari median VP (pitch/yaw); varian `vp_fixed` memakai f0/roll GeoCalib; kontak dari bbox bawah; dimensi anchor pabrik; f bebas.

| Varian combo | f awal | f fit (px) | f GT (px) | Error f | IoU |
|---|---:|---:|---:|---:|---:|
| `vp_contact` + anchor | - | 5386,8 | 3743,8 | **+43,89%** | 0,672 -> 0,716 |
| `vp_fixed` + anchor | 2863,0 (GeoCalib, -23,53%) | 1750,8 | 3743,8 | **-53,24%** | 0,474 -> 0,802 |

**Combo gagal.** f/VP pose/kontak saling menukar; f lari ke batas, bukan ke f GT. Anchor dimensi pabrik tidak menyelamatkan pose. Ini bukan hasil 1,65%; angka 1,65% hanya f-only dengan **pose box GT** (bagian berikut).

### 2.2 Combo 3D box mesh (L/W/H pabrik)

Mesh anchor = 8 sudut box 3D **12,0 x 2,55 x 3,35 m** diproyeksikan, convex hull dibandingkan mask YOLO. Kamera: pitch/yaw dari **median VP pada f**, roll dari **GeoCalib**, f0 GeoCalib sebagai titik awal. Box berdiri di jalan (Z=0); X/Y/yaw box ikut dioptimasi terhadap mask.

| Varian | Yang difit | f fit (px) | f GT (px) | Error f | IoU | Catatan |
|---|---|---:|---:|---:|---:|---|
| `vp_box_contact` | f, yaw; X/Y = kontak bbox tiap f | 5539,2 | 3743,8 | **+47,96%** | 0,795 | 96,7% dari batas atas 2xf0 |
| `vp_box` | f, X, Y, yaw | 5699,8 | 3743,8 | **+52,25%** | 0,878 | 99,5% dari batas atas 2xf0 |
| `vp_contact` | f; yaw=0, kontak bbox tiap f | 5386,8 | 3743,8 | +43,89% | 0,716 | f-only, box tetap |
| `vp_fixed` | f; kamera+kontak dibekukan di f0 | 1750,8 | 3743,8 | -53,24% | 0,802 | f0 GeoCalib -23,53% |

**Sweep f + box pose bebas** (`vp_box_sweep.csv`): di setiap f, X/Y/yaw box di-fit ulang ke mask. Hasilnya IoU **naik monoton** terhadap f, tidak ada minimum interior:

| f (px) | Error f | IoU | Y box (m) |
|---:|---:|---:|---:|
| 2863 (f0 GeoCalib) | -23,53% | 0,8072 | 33,71 |
| 3744 (f GT) | +0,01% | 0,8333 | 42,58 |
| 4500 | +20,20% | 0,8553 | 50,14 |
| 5500 | +46,91% | 0,8749 | 60,05 |
| 6500 | +73,62% | 0,8912 | 70,11 |

**Kenapa gagal (degenerasi f-jarak):**

- Box diketahui tinggi H, berdiri di tanah, dan kontak bawah di piksel bbox. Untuk kamera dengan tinggi h, sinar ground memberi jarak **Z sebanding dengan f**; tinggi box di piksel kira-kira **f H / Z ~ H / k**, hampir konstan. f dan jarak bisa saling menukar tanpa mengubah siluet.
- Mask YOLO adalah **body**, bukan box penuh (roda/ground clearance). Box yang lebih jauh dan lebih datar sedikit lebih cocok dengan mask, jadi IoU terus naik sampai f mentok batas. `vp_box` berhenti di 5699,8 karena batas 2xf0; sweep 6500 masih lebih tinggi (0,891).
- Pose VP hanya konsisten pada f yang benar. Pada f0 GeoCalib yang meleset -23,53%, pitch/yaw VP ikut salah, sehingga kamera dan box tidak pernah "mengunci" f GT.
- Jadi **L/W/H pabrik saja tidak cukup**: dimensi benar, tetapi skala f tidak teramati dari satu box + kontak. Angka 1,65% hanya tercapai karena pose box GT (X/Y/yaw) mengunci degenerasi itu.

### 2.3 Visual mesh anchor

![Mesh anchor SVLD](overlays/mesh_anchor_svld.jpg)

- **Kiri atas:** pose box GT + f GT; IoU 0,813. Garis magenta = wireframe box 3D 12,0 x 2,55 x 3,35 m; garis kuning = kontak bawah; hijau = mask YOLO.
- **Kanan atas:** pose bbox-ground + f GT; box bergeser, IoU 0,752.
- **Kiri bawah:** combo VP `vp_box`, f=5700 (+52,2%), IoU 0,877. Box terlihat hampir sama dengan pose GT, padahal f salah 52%.
- **Kanan bawah:** combo VP `vp_box_contact`, f=5539 (+48,0%), IoU 0,793.
- **Bacaan:** secara visual f=3744 dan f=5700 sama-sama "pas" karena yang terlihat hanya siluet depan; inilah degenerasi f-jarak. IoU justru lebih tinggi di f salah karena box jauh lebih cocok dengan body mask.
- Box 3,35 m sedikit di atas roof; ini konsisten dengan kecurigaan model/dimensi (badge `000667` terlihat BYD, bukan Higer), jadi H perlu dikonfirmasi.

### 2.4 Hasil f-only/anchor (pose GT vs bbox-ground)

| Dimensi box | Pose | f fit (px) | f GT (px) | Error f | IoU (f_gt -> fit) |
|---|---|---:|---:|---:|---:|
| SVLD preset 12,6/2,75/2,8 | GT box | 3624,0 | 3743,8 | **-3,20%** | 0,8955 -> 0,9349 |
| **Pabrik 12,0/2,55/3,35** | **GT box** | **3682,0** | **3743,8** | **-1,65%** | 0,8149 -> 0,8194 |
| Pabrik 12,0/2,55/3,35 | bbox-ground | 3135,4 | 3743,8 | **-16,25%** | 0,7450 -> 0,7983 |

- **Dengan pose GT, dimensi pabrik memberi f error 1,65%**, lebih baik dari preset SVLD 3,20%. Ini bukti bahwa dimensi preset SVLD bukan dimensi bus; dimensi pabrik lebih konsisten dengan kamera GT.
- **Dengan pose bbox-ground, f error 16,25%.** Pose/kontak tetap bottleneck; dimensi pabrik saja tidak cukup tanpa pose yang akurat.
- **1 instance, 1 pose.** Ini belum anchor populasi; butuh 3-5 instance model yang sama dan anotasi manual.
- **IoU mask lebih tinggi pada dimensi preset** (0,935 vs 0,814) karena box preset lebih cocok dengan bentuk body/mask yang terlihat. Itu bukan bukti dimensi preset benar; f GT kamera adalah kriteria, dan dimensi pabrik lebih dekat ke f GT. Mask body vs box memang tidak identik.

---

## 3. Apa yang sudah benar dan belum

**Sudah:**

- Model kendaraan dipilih dari badge yang terbaca (Higer KLQ6129GAHEVC; varian 5K).
- Dimensi pabrik diambil dari halaman spesifikasi resmi/toko: panjang 12.000 mm, lebar 2.550 mm, tinggi 3.120-3.485 mm.
- Dimensi pabrik dipakai, bukan `veh_size` SVLD.
- f diuji terhadap kamera GT yang independen.
- Dimensi pabrik memperbaiki konsistensi f dari 3,20% ke 1,65% (pose GT).

**Belum:**

- Pose box GT masih oracle; belum manual 5 titik/8 sudut.
- **Combo penuh GeoCalib + median VP + anchor gagal:** +43,89% (`vp_contact`), -53,24% (`vp_fixed`), +47,96% (`vp_box_contact`), +52,25% (`vp_box`). Sweep box 3D: IoU naik monoton 0,807 -> 0,891 tanpa optimum f. Angka 1,65% bukan performa combo; itu f-only dengan pose GT.
- Model `000667` diasumsikan sama dengan `003368`; perlu konfirmasi operator.
- Tinggi pabrik punya 5 varian roof (3,120-3,485); yang dipakai 3,350. Varian roof bus `000667` perlu dikonfirmasi visual/operator.
- Baru 1 instance; gate anchor 3-5 instance belum.
- `veh_size` SVLD bukan GT fisik; hasil ini tidak memvalidasi dimensi kendaraan lain.

---

## 4. Langkah berikutnya

1. Konfirmasi model/year dan varian roof Higer KLQ6129GAHEVC5K; halaman spesifikasi sudah memberi L/W/H 12.000 x 2.550 x 3.120-3.485 mm, wheelbase 5.900/6.100 mm.
2. Anotasi manual **5 titik** (body-L/R, lane-L/R, contact) atau 8 sudut pada 3-5 instance Higer; jangan pakai `vertex2d`. Ini yang mengunci X/Y/yaw dan memutus degenerasi f-jarak.
3. Ulangi uji f dengan pose manual; gate anchor: 3-5 instance konsisten **<5%**.
4. Uji **template body-only** (box dinaikkan ~0,3 m dari tanah, tanpa ground clearance/roda) untuk mengurangi bias mask-body vs box; ekspektasi: kurva IoU-vs-f jadi punya optimum interior.
5. Kalau lulus, pakai anchor untuk kalibrasi f/skala di SVLD; error anchor (3-5%) masuk ke semua pengukuran.
6. Bandingkan dengan container 20 ft Cawang (0,2%) sebagai batas atas fisik.

---

## 5. Berkas

| Berkas | Isi |
|---|---|
| `f_factory_pose_gt.csv`, `summary_factory_pose_gt.json` | Dimensi pabrik + pose GT |
| `f_preset_pose_gt.csv`, `summary_preset_pose_gt.json` | Dimensi preset SVLD + pose GT |
| `f_factory_ground.csv`, `summary_factory_ground.json` | Dimensi pabrik + bbox-ground |
| `f_combo_vp_contact.csv`, `summary_combo_vp_contact.json` | Combo GeoCalib+VP+anchor, VP pose per f |
| `f_combo_vp_fixed.csv`, `summary_combo_vp_fixed.json` | Combo GeoCalib+VP+anchor, VP pose pada f0 |
| `f_combo_vp_box_contact.csv`, `summary_combo_vp_box_contact.json` | 3D box mesh; f+yaw, kontak bbox per f |
| `f_combo_vp_box.csv`, `summary_combo_vp_box.json` | 3D box mesh; f+X+Y+yaw |
| `vp_box_sweep.csv`, `vp_box_sweep.json` | Sweep f, box pose di-fit ulang tiap f |
| `overlays/mesh_anchor_svld.jpg` | Visual 4 panel: GT pose, bbox-ground, dua combo VP |
| `../../scripts/svld_f_test_fit.py` | Fitter f; `--ids`, `--dims`, `--vp-contact`, `--vp-fixed`, `--vp-box`, `--vp-box-contact`, `--f-range` |
| `../../scripts/svld_vp_box_sweep.py` | Sweep f + box pose bebas |
| `../../scripts/svld_anchor_overlay.py` | Gambar wireframe mesh anchor di SVLD |

Reproduksi:

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"

# Dimensi pabrik, pose GT
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --out out\svld_f_test\higer_anchor_factory

# Dimensi preset SVLD, pose GT
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --out out\svld_f_test\higer_anchor_preset

# Dimensi pabrik, bbox-ground
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --ground-pose `
  --out out\svld_f_test\higer_anchor_ground

# Combo penuh: GeoCalib + median VP + anchor
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --vp-contact `
  --out out\svld_f_test\higer_combo_vp_contact
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --vp-fixed `
  --out out\svld_f_test\higer_combo_vp_fixed

# Combo 3D box mesh: f + yaw (kontak bbox per f) / f + X + Y + yaw
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --vp-box-contact `
  --out out\svld_f_test\higer_combo_vp_box_contact
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.35 --vp-box `
  --out out\svld_f_test\higer_combo_vp_box

# Sweep f + box pose bebas (bukti degenerasi)
& $py scripts\svld_vp_box_sweep.py
```

