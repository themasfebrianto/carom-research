# VP-Oriented Fixed Template: Kontainer 20 ft Cawang vs Dash Fit

**Tanggal:** 29 November 2026  
**Target:** kontainer 20 ft TEMA di Cawang, frame `t=247`  
**Tujuan:** menempelkan template 3D berukuran tetap ke silhouette, dengan orientasi dari median VP, lalu membandingkan hasilnya dengan dash fit GT Cawang.

---

## 1. Ringkasan

1. **Template ISO 20 ft fixed berhasil menempel** ke kontainer TEMA: IoU **0,9737**, Chamfer **1,56 px** dengan pose dash fit; IoU **0,9720**, Chamfer **1,59 px** dengan pose median VP dan `delta=0`.
2. **Dash fit Cawang konsisten dengan kontainer.** Fit lama yang membebaskan `L/W` memberi **6,046 m** vs ISO **6,058 m** (**-0,20%**) dan **2,437 m** vs **2,438 m** (**-0,04%**). Ini validasi skala yang lebih kuat daripada angka `f` dari kontainer.
3. **Median VP cukup untuk orientasi.** Memaku `delta=0` (sumbu memanjang kontainer sejajar jalan) hanya menurunkan IoU **0,0006** dibanding `delta` bebas. VP tidak perlu diganti dengan pencarian yaw.
4. **Kontainer tidak bisa menggantikan dash fit untuk `f`.** Dengan template fixed dan pose VP, `f` bebas memberi **1111,4 px** (**+2,66%** vs dash `1082,58`); profil `f` memuncak di **1120 px** (**+3,46%**) tetapi gain IoU hanya **0,003** dan kurvanya lebar. Dash fit tidak terbantahkan; kontainer hanya memberi batas konsistensi.
5. **Sisi bawah adalah bagian terlemah.** Bbox template berhenti **~10 px** di atas bbox mask (6% tinggi kontainer). Ini terjadi juga pada fit lama, jadi bukan efek metode baru; kontainer bagian bawah tertutup bak truk dan bibir kontainer. `Z0` jangan diperlakukan sebagai hasil ukur.

---

## 2. Data dan target

| Item | Nilai |
|---|---|
| Citra | `out/timepass/t247.jpg`, 1280x720 |
| Mask | `out/timepass/gsam2_20ft/container_mask_0.npy` (SAM2 container-only) |
| Crop | `[230, 450, 430, 680]` |
| Target | Kontainer 20 ft TEMA |
| Dimensi ISO | `L=6,058 m`, `W=2,438 m`, `H=2,591 m` (standard, bukan high cube) |
| Kamera dash fit | `f=1082,58 px`, pitch `2,432 deg`, yaw `0,271 deg`, `h=8,876 m`, `w=3,60 m`, RMS `1,101 px` |
| Median VP | `(651,4814, 312,4081)` |
| Pose VP pada `f` dash | pitch `2,517 deg`, yaw `0,608 deg` |

**Kenapa kontainer, bukan mobil penumpang?** Di frame Cawang ada banyak mobil, tetapi tidak ada model/year yang bisa dipastikan. Kontainer 20 ft adalah satu-satunya objek di Cawang yang punya dimensi standar dan mask container-only yang sudah diverifikasi (6,046 vs 6,058 m, -0,2%). Mobil well-known akan diuji terpisah di BELMERA/Fortuner dengan template parametrik.

Mask YOLO26-seg tidak dipakai di sini: pada uji Cawang sebelumnya, YOLO26-seg tetap memberi **whole-truck**, bukan container-only, dan untuk panjang whole-truck justru lebih buruk (17,50 m vs 14,04 m). Untuk target kontainer, mask SAM2 container-only adalah input yang benar. YOLO26-seg relevan untuk tahap mobil.

---

## 3. Metode

Template adalah kotak 3D dengan dimensi ISO yang **tidak ikut dioptimasi**. Yang dioptimasi hanya pose:

```text
X, Y, Z0, delta
```

- `X, Y`: posisi 3D kontainer di jalan.
- `Z0`: tinggi alas kontainer di atas jalan (truk).
- `delta`: yaw kontainer relatif terhadap arah jalan; `delta=0` berarti sejajar jalan.

Orientasi kamera dari VP:

```text
psi   = atan((u_vp - cx) / f)
theta = atan((cy - v_p) / f)
```

Proyeksi memakai model pinhole dengan pitch, yaw, tinggi kamera, dan principal point `(640, 360)`. Kotak diproyeksikan ke 8 sudut, lalu diisi dengan convex hull.

Objektif:

```text
loss = (1 - IoU) + 0,03 * Chamfer / normalisasi
```

Chamfer dihitung dua arah: kontur template ke mask, dan kontur mask ke template. Optimasi memakai `differential_evolution`, dilanjutkan polish. Tidak ada `L/W/H` yang bebas.

Kasus yang dijalankan:

| Kasus | Kamera | `delta` | `f` |
|---|---|---|---|
| `dash_free` | dash fit | bebas (+/-3 deg) | fixed 1082,58 |
| `dash_delta0` | dash fit | 0 | fixed 1082,58 |
| `vp_free` | median VP | bebas (+/-3 deg) | fixed 1082,58 |
| `vp_delta0` | median VP | 0 | fixed 1082,58 |
| `vp_free_f` | median VP | 0 | bebas 800-1400 |

Catatan tanda: di model ini `+Y` adalah kiri citra. Fit lama memakai `+Y` kanan, sehingga `Y` lama `-7,54` setara `+7,54` di sini. `image_yaw_deg` adalah sudut sumbu-X objek terhadap sumbu optik kamera (`psi - delta`), bukan heading dunia.

---

## 4. Hasil

### 4.1 Tabel kasus

| Kasus | f (px) | pitch | cam yaw | delta | image yaw | X (m) | Y (m) | Z0 (m) | IoU | Chamfer (px) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `dash_free` | 1082,58 | 2,432 deg | 0,271 deg | +0,157 deg | 0,114 deg | 27,439 | 7,669 | 1,785 | **0,97366** | 1,556 |
| `dash_delta0` | 1082,58 | 2,432 deg | 0,271 deg | 0 | 0,271 deg | 27,511 | 7,688 | 1,763 | 0,97310 | **1,543** |
| `vp_free` | 1082,58 | 2,517 deg | 0,608 deg | +0,112 deg | 0,496 deg | 27,609 | 7,897 | 1,680 | 0,97266 | 1,553 |
| `vp_delta0` | 1082,58 | 2,517 deg | 0,608 deg | 0 | 0,608 deg | 27,637 | 7,900 | 1,671 | 0,97202 | 1,590 |
| `vp_free_f` | **1111,37** | 2,452 deg | 0,592 deg | 0 | 0,592 deg | 28,103 | 7,829 | 1,730 | **0,97427** | **1,505** |
| Fit lama (free L/W) | 1082,6 | 2,432 deg | 0 (model lama) | yaw -0,01 deg | - | 27,470 | -7,540* | 1,772 | 0,9719 | - |

\* Tanda `Y` mengikuti model lama (`+Y` kanan); setara `+7,54` di model baru.

Catatan perbandingan: angka IoU fit lama **0,9719** berasal dari skrip lama dengan mask mentah. Reproyeksi parameter lama memakai model baru memberi **0,9681**; selisih ~0,004 adalah preprocessing (mask dibersihkan, komponen terbesar), bukan bukti metode baru lebih baik. Yang dipakai untuk validasi skala adalah `L/W`, bukan selisih IoU. RMS dash **1,101 px** adalah residual marka dash; Chamfer kontainer **1,56 px** adalah residual kontur objek. Keduanya bukan metrik yang sama, hanya menunjukkan orde residual ~1-1,6 px.

**Bacaan:**

- Template fixed dengan pose dash fit memberi IoU **0,9737** dan Chamfer **1,56 px**.
- Memaku `delta=0` hanya menurunkan IoU **0,0006** (dash) dan **0,0006** (VP). Untuk kontainer yang hampir lurus, yaw memang lemah teramati; VP sudah cukup.
- Pose VP memberi IoU **0,001** lebih rendah dari pose dash. Perbedaan ini setara noise mask/preprocessing, bukan bukti VP lebih buruk.
- `vp_free_f` menaikkan IoU ke **0,9743** dengan `f=1111,37`, tetapi gain terhadap `vp_delta0` (f dash) hanya **0,0023**.

![Overlay dash fit](overlays/dash_free.jpg)

![Overlay median VP, delta=0](overlays/vp_delta0.jpg)

Zoom kontainer:

![Zoom dash fit](overlays/dash_free_zoom.png)

---

## 5. Profil `f`

Profil dihitung dengan pose VP konsisten: untuk setiap `f`, `pitch` dan `yaw` dihitung ulang dari VP yang sama; `delta=0`; hanya `X,Y,Z0` yang difit.

| f (px) | IoU | Chamfer (px) | X (m) | Z0 (m) |
|---:|---:|---:|---:|---:|
| 900 | 0,93795 | 3,164 | 24,365 | 1,300 |
| 1000 | 0,96018 | 2,196 | 26,170 | 1,520 |
| 1080 | 0,97100 | 1,726 | 27,395 | 1,721 |
| **1082,58 (dash)** | **~0,9713** | **~1,71** | ~27,45 | ~1,72 |
| 1100 | 0,97324 | 1,578 | 27,840 | 1,730 |
| **1120 (best)** | **0,97419** | **1,533** | **28,220** | **1,746** |
| 1200 | 0,97084 | 1,710 | 29,640 | 1,850 |
| 1300 | 0,96054 | 2,122 | 31,420 | 1,980 |

![Profil f](f_profile.png)

![Profil Chamfer](f_profile_chamfer.png)

Catatan optimizer: baris `f=1082,58` adalah interpolasi profil (grid 20 px, `maxiter=40`, warm start). Kasus penuh `vp_delta0` pada `f=1082,58` (`maxiter=80`) memberi IoU **0,97202**; selisih ~0,0007 adalah noise optimizer, bukan perbedaan model. Fit `f` bebas penuh (`vp_free_f`) memberi **1111,4 px**, sedangkan profil grid memberi **1120 px**; selisih 0,8% menunjukkan dasar kurva lebar, bukan penentuan `f` yang presisi.

**Bacaan:** kurva punya dasar lebar di sekitar **1100-1160 px**. Dash fit `1082,58` berada di lereng naik, **3,46%** di bawah puncak `1120`. Gain IoU dari 1080 ke 1120 hanya **0,0032**; Chamfer turun dari 1,73 ke 1,53 px. Ini bukan pengukuran `f` yang independen: mengubah `f` bisa dikompensasi dengan menggeser kontainer lebih jauh (`X` 27,4 -> 28,2 m) dan menaikkan `Z0` (1,72 -> 1,75 m). Kontainer saja tidak bisa memaku `f` pada level 1%.

---

## 6. Perbandingan dengan dash fit GT

| Parameter | Dash fit GT | Template fixed, pose dash | Template fixed, pose VP | Selisih VP-dash |
|---|---:|---:|---:|---:|
| `f` | 1082,58 px | 1082,58 (input) | 1082,58 (input) | 0 |
| pitch | 2,432 deg | 2,432 deg | 2,517 deg | +0,085 deg |
| yaw | 0,271 deg | 0,271 deg | 0,608 deg | +0,337 deg |
| `h` | 8,876 m | 8,876 (input) | 8,876 (input) | 0 |
| residual | RMS 1,101 px (dash) | Chamfer 1,556 px | Chamfer 1,590 px | +0,034 px |
| `L` | 6,058 m (ISO) | 6,058 (fixed) | 6,058 (fixed) | 0 |
| `W` | 2,438 m (ISO) | 2,438 (fixed) | 2,438 (fixed) | 0 |

Baris residual membandingkan dua metrik berbeda: RMS dash (marka) dan Chamfer kontur (kontainer). Keduanya hanya menunjukkan orde residual ~1-1,6 px, bukan kesamaan definisi.

**Validasi skala dari fit lama (free `L/W` pada `f` dash):**

| Dimensi | Fit lama | ISO | Galat |
|---|---:|---:|---:|
| `L` | 6,046 m | 6,058 m | **-0,20%** |
| `W` | 2,437 m | 2,438 m | **-0,04%** |

Secara linear, ini memberi `w_est = 3,60 * 6,058/6,046 = 3,607 m` (panjang) dan `3,60 * 2,438/2,437 = 3,602 m` (lebar), median **~3,60 m**. Jadi kontainer 20 ft mendukung anchor `w=3,60 m` di Cawang pada level **~0,2%**; angka ini konsisten dengan laporan `cawang-container-anchor`.

**Apakah `f` dari kontainer bertentangan dengan dash fit?** Tidak pada level yang bisa dipertanggungjawabkan. `f` bebas memberi **+2,66%**; profil memberi puncak **+3,46%**, tetapi gain IoU **0,003** dan kurva lebar. Sebaliknya, fit `L/W` pada `f` dash cocok dengan ISO sampai **0,2%**. Untuk `f`, dash fit (18 residual, RMS 1,101 px) tetap lebih kuat; kontainer adalah **cek konsistensi skala**, bukan pengganti dash fit.

**Apakah median VP konsisten?** Ya. VP memberi pitch **+0,085 deg** dan yaw **+0,337 deg** terhadap dash fit. Dengan `delta=0`, template masih memberi IoU **0,9720**; perbedaan **0,001** dari pose dash. Untuk penempatan mesh, VP memadai; untuk `f`, VP tetap bergantung pada `f` (VP + f GT 95/100 vs VP + f GeoCalib 47/100).

---

## 7. Diagnostik dan batas

1. **Sisi bawah tidak terkontrol.** Bbox template `y=473,0-624,8`; bbox mask `y=473-635`. Template berhenti **10,2 px** (~6% tinggi kontainer) di atas mask. Fit lama juga berhenti di `y~625,3`, jadi ini bukan efek metode baru. Batas bawah kontainer berimpit dengan bak truk/bibir; mask SAM2 dan box sama-sama ambigu di sana, dan tidak ada tekstur kontainer yang jelas di bawahnya. `Z0` bergeser 1,67-1,79 m antar pose; jangan pakai `Z0` atau `H` dari sisi bawah sebagai hasil ukur.
2. **Sisi kiri/atas cocok.** Bbox `x`: template 254,6-417,9 vs mask 252-418 (selisih 2,6 px di kiri, 0,1 px di kanan). Top 473,0 vs 473 (0 px). IoU tinggi didorong oleh atas dan samping.
3. **Yaw lemah teramati.** `delta` bebas hanya menaikkan IoU 0,0006. Ini alasan median VP berguna: ia memberi orientasi tanpa harus mempercayai yaw dari silhouette yang hampir simetris.
4. **Perbedaan IoU <0,002 bukan signifikan.** Mask SAM2, resize 256, dan pembersihan komponen terbesar memberi variasi pada level ini. Jangan klaim VP lebih baik dari dash hanya dari 0,001 IoU.
5. **`f` profile bukan pengukuran.** Skala-kedalaman: kontainer bisa digeser lebih jauh saat `f` naik. Profil hanya menunjukkan batas konsistensi; dash fit tetap sumber `f`.
6. **Dash fit bukan GT independen.** Dash fit di-anchor ke `w=3,60 m`; kontainer memvalidasi anchor itu, bukan menggantikannya.
7. **Satu target, satu frame.** Belum ada klaim populasi. Diperlukan 3-5 kontainer 20 ft lain dan multi-frame.
8. **`H` dipaku 2,591 m.** Semua hasil kondisional pada kontainer standard, bukan high cube 2,896 m. Tipe harus diidentifikasi dari kode/bentuk kontainer, bukan dari fit; `H` yang salah akan menggeser `L/W` dan profil `f`.

Perbandingan box lama (kiri) dan template fixed baru (kanan):

![Perbandingan box lama dan baru](overlays/compare_old_new.png)

---

## 8. Berkas

| Berkas | Isi |
|---|---|
| `cases.csv` | Ringkasan 5 kasus |
| `f_profile.csv` | Profil `f` 900-1300 px |
| `f_profile.png`, `f_profile_chamfer.png` | Plot IoU dan Chamfer vs `f` |
| `summary.json` | Semua parameter, referensi dash fit, profil |
| `fit_dash_free.json` | Detail kasus dash fit, `delta` bebas |
| `fit_vp_delta0.json` | Detail kasus VP, `delta=0` |
| `fit_vp_free_f.json` | Detail kasus `f` bebas |
| `overlays/` | Overlay 5 kasus, zoom, perbandingan box lama/baru |
| `template_dash_free.obj`, `template_vp_delta0.obj` | Box template pada pose hasil fit (X maju, Y lateral, Z atas) |
| `../../scripts/mesh_fit/vp_template_fit.py` | Fitter template fixed + VP |
| `../../scripts/mesh_fit/run_cawang_20ft.py` | Orkestrasi kasus + profil `f` |

Reproduksi:

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"
$env:PYTHONWARNINGS = "ignore"

& $py scripts\mesh_fit\run_cawang_20ft.py --out out/mesh_fit/cawang_20ft

# Satu kasus, mis. pose median VP dengan delta=0:
& $py scripts\mesh_fit\vp_template_fit.py `
  --image out\timepass\t247.jpg `
  --mask out\timepass\gsam2_20ft\container_mask_0.npy `
  --crop 230,450,430,680 `
  --L 6.058 --W 2.438 --H 2.591 `
  --f 1082.58 --h 8.876 --vp 651.4814,312.4081 `
  --y-bounds 2,15 --fix-delta `
  --out out\mesh_fit\cawang_20ft\vp_delta0 `
  --title "20ft ISO template - median VP pose, delta=0"
```

---

## 9. Langkah berikutnya

1. **Template mobil:** Fortuner 2016-2020 di BELMERA (`t=30`) dengan template parametrik body+cabin+roda, mask YOLO26-seg + refinement tepi, dan VP/dash yaw. Ini menguji kasus non-box dan bentuk mesh yang sebenarnya.
2. **Per-edge metric:** tambah residual per sisi (atas/bawah/kiri/kanan) supaya sisi bawah yang 10 px tidak tenggelam di Chamfer rata-rata.
3. **Multi-frame:** `t=246-249` untuk melihat stabilitas `X,Y,Z0,delta` dan IoU; jangan hanya satu frame.
4. **Kontainer 20 ft lain:** 3-5 instance untuk menguji generalisasi anchor 20 ft, sesuai prioritas di `CATATAN-RISET-LENGKAP.md`.
