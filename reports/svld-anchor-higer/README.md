# SVLD Anchor: Higer KLQ6129GAHEVC5K (Dimensi Pabrik)

**Tanggal:** 30 November 2026  
**Tujuan:** memakai satu kendaraan dengan model pasti + dimensi pabrik sebagai anchor skala, seperti container 20 ft di Cawang, lalu menguji f di SVLD.

**Ringkasan:** dimensi pabrik exact **12,0 x 2,55 x 3,35 m** memberi f error **1,65%** dengan pose box GT (preset SVLD 3,20%) dan **16,25%** dengan bbox-ground. Tetapi **combo penuh GeoCalib + median VP + anchor gagal: +43,89% (`vp_contact`) dan -53,24% (`vp_fixed`)**. Anchor dimensi benar, tetapi pose/VP/kontak belum terpisah.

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

Ini yang dimaksud "combo": kamera pose dari GeoCalib + median VP, kontak dari bbox bawah, dimensi anchor pabrik, f bebas.

| Varian combo | f awal | f fit (px) | f GT (px) | Error f | IoU |
|---|---:|---:|---:|---:|---:|
| `vp_contact` + anchor | - | 5386,8 | 3743,8 | **+43,89%** | 0,672 -> 0,716 |
| `vp_fixed` + anchor | 2863,0 (GeoCalib, -23,53%) | 1750,8 | 3743,8 | **-53,24%** | 0,474 -> 0,802 |

**Combo gagal.** f/VP pose/kontak saling menukar; f lari ke batas, bukan ke f GT. Anchor dimensi pabrik tidak menyelamatkan pose. Ini bukan hasil 1,65%; angka 1,65% hanya f-only dengan **pose box GT** (bagian berikut).

Hasil f-only/anchor:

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
- **Combo penuh GeoCalib + median VP + anchor gagal:** +43,89% (`vp_contact`), -53,24% (`vp_fixed`). Angka 1,65% bukan performa combo; itu f-only dengan pose GT.
- Model `000667` diasumsikan sama dengan `003368`; perlu konfirmasi operator.
- Tinggi pabrik punya 5 varian roof (3,120-3,485); yang dipakai 3,350. Varian roof bus `000667` perlu dikonfirmasi visual/operator.
- Baru 1 instance; gate anchor 3-5 instance belum.
- `veh_size` SVLD bukan GT fisik; hasil ini tidak memvalidasi dimensi kendaraan lain.

---

## 4. Langkah berikutnya

1. Konfirmasi model/year dan varian roof Higer KLQ6129GAHEVC5K; halaman spesifikasi sudah memberi L/W/H 12.000 x 2.550 x 3.120-3.485 mm, wheelbase 5.900/6.100 mm.
2. Anotasi manual **5 titik** (body-L/R, lane-L/R, contact) atau 8 sudut pada 3-5 instance Higer; jangan pakai `vertex2d`.
3. Ulangi uji f dengan pose manual; gate anchor: 3-5 instance konsisten **<5%**.
4. Kalau lulus, pakai anchor untuk kalibrasi f/skala di SVLD; error anchor (3-5%) masuk ke semua pengukuran.
5. Bandingkan dengan container 20 ft Cawang (0,2%) sebagai batas atas fisik.

---

## 5. Berkas

| Berkas | Isi |
|---|---|
| `f_factory_pose_gt.csv`, `summary_factory_pose_gt.json` | Dimensi pabrik + pose GT |
| `f_preset_pose_gt.csv`, `summary_preset_pose_gt.json` | Dimensi preset SVLD + pose GT |
| `f_factory_ground.csv`, `summary_factory_ground.json` | Dimensi pabrik + bbox-ground |
| `f_combo_vp_contact.csv`, `summary_combo_vp_contact.json` | Combo GeoCalib+VP+anchor, VP pose per f |
| `f_combo_vp_fixed.csv`, `summary_combo_vp_fixed.json` | Combo GeoCalib+VP+anchor, VP pose pada f0 |
| `../../scripts/svld_f_test_fit.py` | Fitter f; `--ids`, `--dims`, `--vp-contact`, `--vp-fixed` |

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
```

