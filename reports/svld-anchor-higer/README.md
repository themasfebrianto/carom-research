# SVLD Anchor: Higer KLQ6129GAHEVC (Dimensi Pabrik)

**Tanggal:** 30 November 2026  
**Tujuan:** memakai satu kendaraan dengan model pasti + dimensi pabrik sebagai anchor skala, seperti container 20 ft di Cawang, lalu menguji f di SVLD.

---

## 1. Kendaraan yang dipilih

| Item | Nilai |
|---|---|
| Model | **Higer KLQ6129GAHEVC** (badge terbaca di `real_scene_cam0_003368`) |
| Instance uji | `0cam_bus_000667` (teal, route 313, terlihat penuh) |
| Alasan | Route 313 dan bodi sama dengan Higer 003368; 000667 tidak terpotong, 003368 bbox bawah terpotong |
| Dimensi pabrik (kelas KLQ6129G) | **12,000 x 2,550 x 3,380 m** (varian tinggi 3,15/3,38; GAHEVC perlu datasheet final) |
| Dimensi SVLD `veh_size` | 12,600 x 2,750 x 2,800 m |
| Selisih preset vs pabrik | L +5,0%; W +7,8%; H -17,2% (pakai 3,38) |

**Catatan model:** teks **HIGER / KLQ6129GAHEVC** terbaca pada bus putih `003368`; bus teal `000667` ada di route 313 yang sama dan bentuk bodi sama. Ini asumsi fleet/model yang perlu dikonfirmasi operator/datasheet. Dimensi pabrik yang dipakai adalah kelas KLQ6129G; varian hybrid GAHEVC dapat berbeda tinggi.

---

## 2. Uji f

Mask YOLO11n-seg untuk `0cam_bus_000667`; kamera GT SVLD (f=3743,78; phi/theta/h GT); f difit ke mask dengan box diketahui. Pose box:

- **pose GT** (X/Y/yaw dari anotasi box) = batas atas terkontrol.
- **bbox-ground** (X/Y dari bbox bawah + bidang jalan) = pose realistis.

Hasil:

| Dimensi box | Pose | f fit (px) | f GT (px) | Error f | IoU (f_gt -> fit) |
|---|---|---:|---:|---:|---:|
| SVLD preset 12,6/2,75/2,8 | GT box | 3624,0 | 3743,8 | **-3,20%** | 0,8955 -> 0,9349 |
| **Pabrik 12,0/2,55/3,38** | **GT box** | **3682,0** | **3743,8** | **-1,65%** | 0,8105 -> 0,8136 |
| Pabrik 12,0/2,55/3,38 | bbox-ground | 3135,4 | 3743,8 | **-16,25%** | 0,7395 -> 0,7996 |

- **Dengan pose GT, dimensi pabrik memberi f error 1,65%**, lebih baik dari preset SVLD 3,20%. Ini bukti bahwa dimensi preset SVLD bukan dimensi bus; dimensi pabrik lebih konsisten dengan kamera GT.
- **Dengan pose bbox-ground, f error 16,25%.** Pose/kontak tetap bottleneck; dimensi pabrik saja tidak cukup tanpa pose yang akurat.
- **1 instance, 1 pose.** Ini belum anchor populasi; butuh 3-5 instance model yang sama dan anotasi manual.
- **IoU mask lebih tinggi pada dimensi preset** (0,935 vs 0,814) karena box preset lebih cocok dengan bentuk body/mask yang terlihat. Itu bukan bukti dimensi preset benar; f GT kamera adalah kriteria, dan dimensi pabrik lebih dekat ke f GT. Mask body vs box memang tidak identik.

---

## 3. Apa yang sudah benar dan belum

**Sudah:**

- Model kendaraan dipilih dari badge yang terbaca (Higer KLQ6129GAHEVC).
- Dimensi pabrik dipakai, bukan `veh_size` SVLD.
- f diuji terhadap kamera GT yang independen.
- Dimensi pabrik memperbaiki konsistensi f dari 3,20% ke 1,65% (pose GT).

**Belum:**

- Pose box GT masih oracle; belum manual 5 titik/8 sudut.
- Model `000667` diasumsikan sama dengan `003368`; perlu konfirmasi operator.
- Dimensi varian GAHEVC (tinggi 3,15 vs 3,38) perlu datasheet resmi.
- Baru 1 instance; gate anchor 3-5 instance belum.
- `veh_size` SVLD bukan GT fisik; hasil ini tidak memvalidasi dimensi kendaraan lain.

---

## 4. Langkah berikutnya

1. Konfirmasi model/year dan datasheet resmi Higer KLQ6129GAHEVC (L/W/H, wheelbase, definisi bodi).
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
| `../../scripts/svld_f_test_fit.py` | Fitter f; `--ids`, `--dims` untuk anchor |

Reproduksi:

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"

# Dimensi pabrik, pose GT
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.38 --out out\svld_f_test\higer_anchor_factory

# Dimensi preset SVLD, pose GT
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --out out\svld_f_test\higer_anchor_preset

# Dimensi pabrik, bbox-ground
& $py scripts\svld_f_test_fit.py --ids 0cam_bus_000667 `
  --dims 12.0,2.55,3.38 --ground-pose `
  --out out\svld_f_test\higer_anchor_ground
```
