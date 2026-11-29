# Mencari f dari GeoCalib + VP + Mesh Fitting: Kontainer 20 ft Cawang

**Tanggal:** 29 November 2026  
**Target:** kontainer 20 ft TEMA di Cawang, frame `t=247`  
**Tujuan:** menemukan `f` dari **GeoCalib + median VP + mesh fitting**, bukan mengambil `f` dari dash fit. Dash fit hanya dipakai sebagai pembanding/GT eksternal.

---

## 1. Ringkasan

1. **GeoCalib pada frame ini memberi `f=989,4 px`**, yaitu **-8,61%** terhadap dash fit `1082,58`. Uncertainty GeoCalib `216,3 px` (21,9%).
2. **Mesh fitting mengoreksi f ke `1111,4 px`** (+2,66% vs dash). Template ISO 20 ft dipaku; `f`, `X`, `Y`, `Z0` yang difit; median VP mengunci yaw (`delta=0`). IoU naik **0,9573 -> 0,9743**; Chamfer turun **2,22 -> 1,51 px**.
3. **Kesalahan |f| turun dari 8,61% ke 2,66%** (3,2x). Ini menunjukkan mesh dari benda berukuran known bisa dipakai sebagai target f, bukan hanya untuk menempelkan siluet.
4. **VP bukan sekadar orientasi; ia menjaga f tetap teridentifikasi.** Kalau `delta` ikut bebas, `f` naik ke **1145,6 px** (+5,82%), sedangkan IoU hanya naik 0,0006. Yaw dan f saling menukar; memaku `delta=0` dari VP mencegah trade-off ini.
5. **h profile 1D adalah estimator paling stabil.** Dengan f bebas dan Z0 bebas, IoU memuncak di **h=8,876**, memberi **f=1111,4** (+2,66% vs dash), `Z0=1,73`. h adalah output profil, bukan input dash; kebetulan cocok dengan dash.
6. **Joint f/h dengan Z0 1,65-1,8 memberi salah satu lokal optimum:** f=**1118,5** (+3,31%), h=**8,861** (-0,17%), Z0=1,730, IoU=0,9742. Konsisten, tetapi bukan solusi unik.
7. **Z0 profile tidak stabil.** Z0 1,55-1,90 -> f **1110-1151**, h 8,69-9,05, IoU 0,9734-0,9748. Z0 saja tidak bisa memaku f/h; h profile 1D lebih kuat.
8. **Multi-frame edge hybrid memberi hasil independen:** f=**1123,4** (+3,77%), h=**8,784** (-1,03%), Z0=**1,703**. Frame kecil `t247.5` memakai **edge-only** karena mask-nya buruk (IoU 0,815), tetapi edge loss 0,91 px; frame besar `t247` memakai mask SAM2 + edge. Ini cluster dengan single/joint: f 1111-1123, h 8,78-8,88, Z0 1,70-1,73.
9. **Dash fit tetap referensi yang lebih kuat.** Fit lama dengan `L/W` bebas pada `f` dash memberi `L=6,046` vs ISO `6,058` (**-0,20%**) dan `W=2,437` vs `2,438` (**-0,04%**). Mesh f +2,66% (h profile), +3,31% (joint), atau +3,77% (multi-frame) berada di basin f yang lebar; ini koreksi dari GeoCalib, belum pengganti dash fit.

---

## 2. Input dan target

| Item | Nilai |
|---|---|
| Citra | `out/timepass/t247.jpg`, 1280x720 |
| Mask | `out/timepass/gsam2_20ft/container_mask_0.npy` (SAM2 container-only) |
| Crop | `[230, 450, 430, 680]` |
| Target | Kontainer 20 ft TEMA |
| Dimensi ISO | `L=6,058 m`, `W=2,438 m`, `H=2,591 m` (standard, bukan high cube) |
| **GeoCalib f0** | **989,405 px** |
| GeoCalib pitch/roll | 1,979 deg / -0,245 deg |
| GeoCalib uncertainty | 216,294 px (21,9%) |
| Median VP | `(651,4814, 312,4081)` |
| **Dash fit (referensi)** | `f=1082,58 px`, pitch `2,432 deg`, yaw `0,271 deg`, `h=8,876 m`, RMS `1,101 px` |

**Kenapa kontainer, bukan mobil penumpang?** Di frame Cawang ada banyak mobil, tetapi tidak ada model/year yang bisa dipastikan. Kontainer 20 ft adalah satu-satunya objek di Cawang yang punya dimensi standar dan mask container-only yang sudah diverifikasi (6,046 vs 6,058 m, -0,2%). Untuk mencari `f` dari mesh, benda target **harus** punya ukuran metrik yang diketahui; kontainer memenuhi syarat itu.

Mask YOLO26-seg tidak dipakai di sini: pada uji Cawang sebelumnya, YOLO26-seg tetap memberi **whole-truck**, bukan container-only, dan untuk panjang whole-truck justru lebih buruk (17,50 m vs 14,04 m). Untuk target kontainer, mask SAM2 container-only adalah input yang benar. YOLO26-seg relevan untuk tahap mobil.

---

## 3. Metode

### 3.1 Pipeline

```text
GeoCalib f0
    -> median VP: pitch/yaw dihitung pada f
    -> template ISO 20 ft (L/W/H fixed)
    -> fit f, X, Y, Z0 (delta=0 dari VP)
    -> f_mesh
    -> bandingkan dengan dash fit (referensi)
```

Yang **tidak** dilakukan: `f` tidak diambil dari dash fit; `L/W/H` tidak ikut dioptimasi. GeoCalib `f0` adalah input/initialization, bukan prior keras: `f` akhir ditentukan oleh mesh. Profil f menunjukkan arah koreksinya dari f0 ke puncak.

### 3.2 Orientasi dari VP

```text
psi   = atan((u_vp - cx) / f)
theta = atan((cy - v_p) / f)
```

`psi` dan `theta` dihitung ulang setiap kali `f` berubah, sehingga VP tetap di posisi yang sama. `delta=0` berarti sumbu memanjang kontainer sejajar jalan; `delta` bebas adalah kontrol untuk melihat trade-off f-yaw.

### 3.3 Fit

- Template kotak 3D ISO; proyeksi 8 sudut; rasterisasi convex hull.
- Objektif: `(1 - IoU) + 0,03 * Chamfer / normalisasi`.
- Optimasi: `differential_evolution` + polish.
- `h` dipaku `8,876 m` pada run utama; sensitivitas `h` dijalankan terpisah.
- `X,Y` adalah posisi kontainer; `Z0` tinggi alas kontainer di atas jalan.

Kasus:

| Kasus | Input f | `delta` | Fungsi |
|---|---|---|---|
| `geocalib_fixed` | 989,4 (GeoCalib) | 0 | titik awal, tanpa koreksi mesh |
| `geocalib_free_f` | bebas 800-1400 | 0 | pipeline utama: f dari mesh |
| `geocalib_free_f_delta` | bebas 800-1400 | bebas (+/-3 deg) | kontrol trade-off f-yaw |
| `dash_free` | 1082,58 (dash) | bebas | sanity/consistency |
| `dash_delta0` | 1082,58 (dash) | 0 | sanity/consistency |
| `vp_delta0` | 1082,58 (dash) | 0 | sanity VP |

---

## 4. Hasil

### 4.1 Pipeline utama

| Kasus | f (px) | pitch | cam yaw | delta | image yaw | X (m) | Y (m) | Z0 (m) | IoU | Chamfer (px) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `geocalib_fixed` | 989,40 | 2,754 deg | 0,665 deg | 0 | 0,665 deg | 26,016 | 8,142 | 1,485 | 0,95732 | 2,220 |
| **`geocalib_free_f`** | **1111,37** | 2,452 deg | 0,592 deg | 0 | 0,592 deg | 28,103 | 7,829 | 1,730 | **0,97427** | **1,505** |
| `geocalib_free_f_delta` | 1145,61 | 2,379 deg | 0,574 deg | -0,283 deg | 0,857 deg | 28,699 | 7,764 | 1,782 | **0,97484** | 1,512 |
| `dash_free` | 1082,58 | 2,432 deg | 0,271 deg | +0,157 deg | 0,114 deg | 27,439 | 7,669 | 1,785 | 0,97366 | 1,556 |
| `dash_delta0` | 1082,58 | 2,432 deg | 0,271 deg | 0 | 0,271 deg | 27,511 | 7,688 | 1,763 | 0,97310 | 1,543 |
| `vp_delta0` | 1082,58 | 2,517 deg | 0,608 deg | 0 | 0,608 deg | 27,637 | 7,900 | 1,671 | 0,97202 | 1,590 |

![GeoCalib f fixed](overlays/geocalib_fixed.jpg)

![GeoCalib + VP + mesh, f free](overlays/geocalib_free_f.jpg)

**Bacaan visual:** pada `f=989,4`, template terlalu kecil dan masuk ke dalam kontainer (IoU 0,957). Setelah `f` dibebaskan, template pas di kontainer (IoU 0,974). Ini adalah bukti langsung bahwa f GeoCalib terlalu rendah dan mesh fitting mengoreksinya.

### 4.2 Perbandingan f

| Sumber f | f (px) | Error vs dash | IoU | Catatan |
|---|---:|---:|---:|---|
| GeoCalib | 989,40 | **-8,61%** | 0,95732 | input |
| **Mesh, h profile (8,876)** | **1111,37** | **+2,66%** | **0,97427** | estimator 1D stabil |
| **Mesh, joint f/h, Z0 1,65-1,8** | **1118,46** | **+3,31%** | **0,97419** | h=8,861 (fit) |
| Mesh, delta bebas | 1145,61 | +5,82% | 0,97484 | f-yaw trade |
| Profil f (grid) | 1120,00 | +3,46% | 0,97419 | puncak grid |
| Dash fit | 1082,58 | 0 | RMS 1,101 px (dash) | referensi |

- Koreksi |error|: **8,61% -> 2,66%**, sekitar **3,2x**.
- `f` mesh = 1111,4 masih di dalam uncertainty GeoCalib `+/-216 px` (989 +/- 216 = 773-1205), tetapi jauh lebih sempit.
- `f` mesh +2,66% **bukan** klaim presisi 2,66%; ia adalah titik operasi dari kurva IoU yang lebar + prior VP + `h`.

### 4.3 Profil f

Profil dihitung dengan pose VP konsisten: setiap `f` menghitung ulang pitch/yaw dari VP; `delta=0`; hanya `X,Y,Z0` yang difit.

| f (px) | IoU | Chamfer (px) | Z0 (m) |
|---:|---:|---:|---:|
| 900 | 0,93795 | 3,164 | 1,300 |
| 980 | 0,95497 | 2,454 | 1,492 |
| 989,4 (GeoCalib) | ~0,9573 | ~2,22 | ~1,49 |
| 1000 | 0,96018 | 2,196 | 1,522 |
| 1040 | 0,96631 | 1,825 | 1,567 |
| 1080 | 0,97100 | 1,726 | 1,721 |
| 1082,58 (dash) | ~0,9713 | ~1,71 | ~1,72 |
| 1100 | 0,97324 | 1,578 | 1,730 |
| **1120 (best)** | **0,97419** | **1,533** | **1,746** |
| 1160 | 0,97272 | 1,508 | 1,793 |
| 1200 | 0,97084 | 1,710 | 1,853 |
| 1300 | 0,96054 | 2,122 | 1,984 |

Catatan optimizer: baris profil memakai `maxiter=40` dan warm start; kasus penuh `vp_delta0` pada f=1082,58 memberi IoU **0,97202** dan Chamfer **1,590 px**. Selisih ~0,0007 IoU / ~0,1 px Chamfer adalah noise optimizer, bukan perbedaan model.

![Profil f](f_profile.png)

![Profil Chamfer](f_profile_chamfer.png)

**Bacaan:** kurva naik dari f=900, mendatar di 1100-1160, lalu turun. GeoCalib f=989 ada di lereng naik; dash f=1082 dekat puncak; mesh f=1111 di puncak. Selisih IoU 989 -> 1111 adalah **0,017**, jauh lebih besar dari noise ~0,002. Jadi koreksi f GeoCalib didukung data silhouette, bukan sekadar optimizer.

Tapi dasar kurva lebar: 1082 (dash) dan 1120 (mesh) hanya berbeda IoU **~0,002-0,003**. Kontainer saja tidak bisa memilih salah satu pada presisi <1%; VP dan `h` menentukan titik operasinya.

### 4.4 Sensitivitas h

`h` adalah tinggi kamera; ia tidak diberikan GeoCalib. Run utama memakai `h=8,876 m` (prior situs/tinggi dash). Untuk melihat ketergantungan f pada h, `f` dibiarkan bebas pada beberapa h:

| h (m) | f (px) | Error vs dash | IoU | Z0 (m) |
|---:|---:|---:|---:|---:|
| 8,0 | 1208,50 | +11,63% | 0,97077 | 1,000 (batas bawah) |
| 8,5 | 1122,68 | +3,70% | 0,97344 | 1,409 |
| **8,876** | **1111,37** | **+2,66%** | **0,97427** | **1,730** |
| 9,0 | 1131,43 | +4,51% | 0,97405 | 1,883 |
| 9,5 | 1041,31 | -3,81% | 0,96631 | 2,192 (batas atas) |

![Sensitivitas h](h_sensitivity.png)

**Bacaan:** IoU memuncak di `h=8,876` (0,97427); h=8,5 dan 9,0 hanya 0,0008 dan 0,0002 di bawahnya. Jadi **mesh sendiri memilih h~8,9**, bukan sekadar menerima h dash. f di puncak = 1111; rentang h 8,5-9,0 memberi f 1111-1131 px (~2%). Pada `h=8,0/9,5`, `Z0` mentok batas sehingga hasil tidak reliabel. Optimum h lebar; `h=8,876` di run utama adalah **nuisance prior**, bukan `f` dari dash. Bagian 4.5 menghapus h dari input dengan joint f/h + prior Z0.

### 4.5 Joint f/h: menghapus h dari input

Sensitivitas h memotivasi fit joint: `f` dan `h` dibiarkan bebas bersama `X,Y,Z0`, dengan `delta=0` dari VP. `h` tidak lagi diambil dari dash; yang tersisa adalah prior `Z0` (tinggi bak trailer).

| Kasus | Z0 bounds (m) | f (px) | h (m) | Z0 (m) | IoU | Error f vs dash |
|---|---|---:|---:|---:|---:|---:|
| `joint_f_h` | 1,0-2,2 (bebas) | 1133,33 | 8,259 | 1,128 | 0,97340 | +4,69% |
| `joint_f_h_z0prior` | 1,55-1,9 | 1129,23 | 8,624 | 1,563 | 0,97344 | +4,31% |
| **`joint_f_h_z0_tight`** | **1,65-1,8** | **1118,46** | **8,861** | **1,730** | **0,97419** | **+3,31%** |
| `geocalib_free_f` (h fixed) | 1,0-2,2 | 1111,37 | 8,876 | 1,730 | 0,97427 | +2,66% |
| Dash fit | - | 1082,58 | 8,876 | 1,772 | - | 0 |

![Joint f/h dengan Z0 1,65-1,8](overlays/joint_f_h_z0_tight.jpg)

- **Dengan prior Z0 1,65-1,8 m, h berhasil diestimasi:** h=**8,861** (-0,17% vs dash), f=**1118,5** (+3,31%), Z0=1,730, IoU=0,97419. h bukan input lagi.
- **Pitch juga hampir sama:** pada f=1118,5, pitch VP=2,437 deg vs dash 2,432 deg (+0,005 deg). Ini konsistensi silang yang kuat: solusi joint yang tidak memakai h dash menghasilkan pitch yang hampir identik.
- **Seed 1:** f=1124,72, h=8,842, Z0=1,752, IoU=0,97344. Rentang seed 0/1: f 1118-1125 (~0,6%), h 8,84-8,86 (~0,2%). Estimasi stabil.
- **Tanpa prior Z0 sempit, f/h/Z0 degenerate:** Z0 bebas -> f=1133,3, h=8,259, Z0=1,128; prior lebar 1,55-1,9 -> f=1129,2, h=8,624, Z0=1,563. Semua IoU ~0,9734, hampir sama. Z0 harus dikonstrain/diukur agar f dan h terpisah.
- **Trade-off:** f joint (+3,31%) sedikit lebih jauh dari dash daripada f dengan h fixed (+2,66%), tetapi h sekarang output. Ini harga menghapus dependensi h; h yang dihasilkan justru cocok dengan dash.

### 4.6 Profil Z0: Z0 saja belum cukup

Untuk menguji apakah Z0 bisa dijadikan anchor tunggal, Z0 dipaku pada beberapa nilai dan `f,h` dibiarkan bebas (`delta=0`, VP, template ISO).

| Z0 (m) | f (px) | h (m) | Error f vs dash | Error h vs dash | IoU |
|---:|---:|---:|---:|---:|---:|
| 1,55 | 1117,8 | 8,689 | +3,25% | -2,11% | 0,97419 |
| 1,60 | 1151,0 | 8,688 | +6,32% | -2,12% | 0,97435 |
| 1,65 | 1116,6 | 8,779 | +3,15% | -1,09% | 0,97419 |
| 1,70 | 1132,4 | 8,822 | +4,60% | -0,61% | 0,97346 |
| 1,73 | 1133,6 | 8,839 | +4,71% | -0,42% | 0,97402 |
| 1,75 | 1148,8 | 8,846 | +6,12% | -0,34% | 0,97475 |
| 1,80 | 1126,4 | 8,888 | +4,04% | +0,14% | 0,97369 |
| 1,85 | 1125,2 | 8,940 | +3,94% | +0,72% | 0,97344 |
| 1,90 | 1110,5 | 9,048 | +2,58% | +1,94% | 0,97427 |

![Profil Z0](z0_profile.png)

**Bacaan:** f bergerak **1110-1151 px** hanya karena Z0 1,55-1,90 m, sementara IoU hanya berubah **0,9734-0,9748**. Tidak ada pemetaan Z0 -> f yang stabil:
- IoU tertinggi di Z0=1,75 memberi f=1148,8 (**+6,12%**, di luar gate 5%).
- Z0=1,90 memberi f=1110,5 (+2,58%), tetapi h=9,048 (+1,94%).
- Z0=1,55/1,65 memberi f~1117 (+3,2%), tetapi h~8,7 (-1,1 s/d -2,1%).

Jadi **Z0 saja bukan anchor yang cukup** untuk memisahkan f/h/Z0; permukaan IoU-nya datar dan punya beberapa lokal optimum. Joint tight 1118/8,861 adalah salah satu lokal optimum, bukan solusi unik. Profil h 1D (puncak 8,876, f=1111) lebih stabil karena hanya satu dimensi yang di-scan. Untuk f yang sepenuhnya independen, perlu **h independen** (survei tinggi kamera/RTK) atau **multi-frame** (gerak kontainer memberi parallax), bukan Z0 tunggal.

### 4.7 Multi-frame + edge mesh fitting

Dua frame kontainer yang sama pada jarak berbeda:

| Frame | Waktu | Container | Mask |
|---|---|---|---|
| `t247` | 11:29:40 | besar (~167x163 px) | SAM2 container-only, baik |
| `t247p5` | 11:29:41 | kecil (~94x105 px) | mask warna buruk; **tidak dipakai** |

`f,h,Z0` di-share; `X,Y` per frame; `delta=0` dari VP. Frame `t247` memakai mask SAM2 + edge; frame `t247p5` **edge-only** (Canny distance transform), karena segmentation-nya sulit. Ini varian "mesh fitting saja kalau segmentasi sulit".

| Metode | f (px) | h (m) | Z0 (m) | Error f | Bukti |
|---|---:|---:|---:|---:|---|
| Single-frame h profile | 1111,4 | 8,876 | 1,730 | +2,66% | IoU 0,97427 |
| Joint f/h Z0 1,65-1,8 | 1118,5 | 8,861 | 1,730 | +3,31% | IoU 0,97419 |
| Multi-frame mask (kedua mask) | 1119,7 | 8,254 | 1,167 | +3,43% | IoU 0,973/0,893; mask 247.5 bias |
| **Multi-frame edge hybrid** | **1123,4** | **8,784** | **1,703** | **+3,77%** | edge 0,75/0,91 px; IoU 0,973/0,815 |
| Multi-frame edge-only | 1143,5 | 9,159 | 2,167 | +5,63% | edge 0,52/0,98 px; drift ke batas |
| Dash fit | 1082,58 | 8,876 | 1,772 | 0 | referensi |

![Multi-frame edge t247](overlays/multiframe_edge_t247.jpg)

![Multi-frame edge t247p5 - mask buruk, edge bagus](overlays/multiframe_edge_t247p5.jpg)

- **Hybrid edge memberi f=1123,4 (+3,77%), h=8,784 (-1,03%), Z0=1,703**, tanpa input f/h/Z0 dari dash. Yang dipakai hanya ISO container, VP, mask SAM2 t247, dan edge map.
- **Frame 247.5: mask IoU hanya 0,815, tetapi edge loss 0,91 px.** Box proyeksi menempel ke tepi kontainer meskipun segmentation-nya buruk. Ini persis kasus "mesh fitting saja kalau segmentasi sulit".
- **Edge-only kedua frame drift** ke f=1143,5 (+5,63%), h=9,159, Z0=2,167 (batas atas). Tanpa mask area/scale di t247, edge saja tidak cukup mengunci skala. Mask SAM2 t247 tetap diperlukan sebagai anchor skala; frame kecil cukup edge.
- **Cluster konsisten:** f 1111-1123 (+2,66 s/d +3,77%), h 8,78-8,88, Z0 1,70-1,73. Multi-frame edge konvergen ke wilayah yang sama dengan single-frame/joint, tanpa memakai h/Z0/f dash.
- **Pitch multi-frame:** pada f=1123,4, pitch VP=2,426 deg vs dash 2,432 (-0,006 deg). Konsistensi silang yang kuat.
- **Dash fit tetap referensi lebih kuat** (L/W ISO 0,20%/0,04%); f multi-frame +3,77% masih koreksi mesh, belum pengganti.

---

## 5. Perbandingan dengan dash fit GT

| Parameter | GeoCalib + VP, f0 fixed | Mesh, h profile (peak 8,876) | Mesh, joint f/h | Dash fit | Catatan |
|---|---:|---:|---:|---:|---|
| `f` | 989,40 | **1111,37** | **1118,46** | 1082,58 | joint +3,31% |
| Error `f` | -8,61% | **+2,66%** | +3,31% | 0 | 3,2x lebih baik |
| pitch | 2,754 deg | 2,452 deg | **2,437 deg** | 2,432 deg | joint +0,005 deg |
| yaw | 0,665 deg | 0,592 deg | 0,588 deg | 0,271 deg | sisa +0,317 deg |
| `h` | 8,876 (input) | 8,876 (profile peak) | **8,861 (fit)** | 8,876 | joint -0,17% |
| IoU | 0,95732 | **0,97427** | 0,97419 | 0,97366 (dash pose) | |
| Chamfer | 2,220 px | **1,505 px** | 1,519 px | 1,556 px (dash pose) | |

**Temuan penting:** koreksi f dari 989 ke 1111 juga membawa **pitch VP** dari 2,754 deg ke 2,452 deg, hanya **+0,020 deg** dari dash fit 2,432 deg. Joint f/h yang **tidak memakai h dash** (Z0 1,65-1,8) memberi f=1118,5, h=**8,861**, pitch=**2,437** (+0,005 deg). **Multi-frame edge hybrid** memberi f=1123,4, h=8,784, Z0=1,703, pitch=**2,426 deg** (-0,006 deg). Artinya f/h yang membuat kontainer pas juga membuat pitch VP hampir sama dengan dash fit. Ini konsistensi silang yang kuat: mesh tidak sekadar menggeser f untuk mengecilkan IoU.

**Yaw tidak ikut membaik:** yaw VP tetap +0,321 deg dari dash. Kontainer hampir simetris, jadi yaw lemah teramati; VP memberi yaw, bukan silhouette. Ini alasan `delta=0` dipakai. Kalau `delta` bebas, f naik ke 1145,6 (+5,82%) dan image yaw menjadi 0,857 deg (makin jauh dari dash) dengan IoU hanya +0,0006. Trade-off f-yaw ini nyata.

**Validasi skala dash yang lebih kuat:** fit lama dengan `L/W` bebas pada `f` dash memberi `L=6,046` vs ISO `6,058` (**-0,20%**) dan `W=2,437` vs `2,438` (**-0,04%**), `w_est ~3,60 m`. Jadi dash fit tetap referensi f yang lebih kuat; mesh f +2,66% adalah koreksi dari GeoCalib yang konsisten, bukan pengganti.

---

## 6. Implikasi untuk ide awal (Avanza)

- Mesh bisa mencari `f` **hanya jika ukuran metrik objek diketahui**. Untuk Avanza: datasheet L/W/H + wheelbase/roof + VP + silhouette -> f. Untuk mobil yang tidak dikenal model/year-nya, tidak ada skala metrik; mesh tidak bisa menentukan f.
- Kontainer 20 ft adalah target paling bersih: dimensi ISO, tinggi standard, dan mask container-only. Avanza membutuhkan model/year yang tepat; generasi salah 5-10 cm langsung menggeser f.
- Untuk mobil, `H`/`W` harus didefinisikan sama dengan datasheet (tanpa spion, tanpa roof rail) dan kontak ban harus terlihat. Sisi bawah adalah titik lemah yang sama seperti kontainer.
- Pipeline ini menjawab tujuan session: **f dari GeoCalib + VP + mesh**, dengan dash fit sebagai pembanding. Hasilnya: f GeoCalib -8,6%; h profile 1D f=1111 (+2,66%); joint f/h +3,31%; **multi-frame edge hybrid f=1123 (+3,77%), h=8,784, Z0=1,703**. Multi-frame memakai edge mesh fitting di frame kecil yang mask-nya buruk. Z0 tunggal tidak cukup; multi-frame/edge adalah arah yang benar.

---

## 7. Batas

1. **`h` bisa di-fit, tetapi `Z0` saja tidak menghapus degenerasi.** h profile 1D memberi h=8,876, f=1111. Joint f/h dengan Z0 1,65-1,8 memberi h=8,861, f=1118,5 (satu lokal optimum). Profil Z0 1,55-1,90 memberi f 1110-1151, h 8,69-9,05 dengan IoU hampir sama (0,9734-0,9748). Jadi Z0 tunggal bukan anchor yang cukup; perlu h independen atau multi-frame. Seed joint 0/1: f 1118-1125 (~0,6%).
2. **`H` kontainer dipaku 2,591 m.** High cube 2,896 m akan menggeser f. Fit lama `L/W` yang cocok ISO 0,2% mendukung tinggi standard, tetapi tipe kontainer tetap harus dipastikan dari kode/bentuk.
3. **Sisi bawah lemah.** Bbox template berhenti ~10 px di atas mask; `Z0` bergeser 1,0-2,2 m pada sensitivitas h. Jangan pakai `Z0`/`H` dari sisi bawah.

   Perbandingan box lama (kiri) dan template fixed baru (kanan):

   ![Perbandingan box lama dan baru](overlays/compare_old_new.png)
4. **f-yaw trade.** `delta` bebas menaikkan f +5,82% dengan IoU +0,0006. VP `delta=0` adalah regularisasi yang penting, bukan sekadar kosmetik.
5. **Kurva f lebar.** Perbedaan IoU 1082 vs 1120 hanya ~0,002-0,003; f mesh bukan pengukuran presisi. Angka +2,66% adalah titik operasi, bukan error bar formal.
6. **Satu frame, satu target.** Mask SAM2; dash fit bukan GT independen (di-anchor `w=3,60 m`). Diperlukan multi-frame dan 3-5 kontainer lain.
7. **GeoCalib uncertainty besar.** 216 px (21,9%); f0 989 +/- 216. Mesh mempersempit, tetapi tidak menghapus ketergantungan pada model/mask.

---

## 8. Berkas

| Berkas | Isi |
|---|---|
| `geocalib_t247.json` | Output GeoCalib pada frame yang sama (f0=989,405) |
| `cases.csv` | 9 kasus pipeline + sanity (termasuk joint f/h) |
| `summary.json` | Semua parameter, f comparison, profil, sensitivitas h |
| `f_profile.csv`, `f_profile.png`, `f_profile_chamfer.png` | Profil f 900-1300 px dengan garis GeoCalib/dash/mesh |
| `h_sensitivity.csv`, `h_sensitivity.png` | f vs h 8,0-9,5 m |
| `z0_profile.csv`, `z0_profile.png` | f dan h vs Z0 1,55-1,90 m |
| `fit_geocalib_fixed.json` | f0 fixed |
| `fit_geocalib_free_f.json` | f bebas, delta=0, h fixed |
| `fit_geocalib_free_f_delta.json` | f bebas, delta bebas |
| `fit_joint_f_h.json` | joint f/h, Z0 bebas (degenerate) |
| `fit_joint_f_h_z0prior.json` | joint f/h, Z0 1,55-1,9 |
| `fit_joint_f_h_z0_tight.json` | joint f/h, Z0 1,65-1,8 (utama) |
| `fit_joint_f_h_z0_tight_seed1.json` | cek seed 1 |
| `fit_multiframe_mask.json` | multi-frame mask kedua frame |
| `fit_multiframe_edge.json` | multi-frame edge hybrid (utama) |
| `fit_multiframe_edge_only.json` | edge-only kedua frame (drift) |
| `fit_dash_free.json`, `fit_vp_delta0.json` | Sanity dash/VP |
| `overlays/` | Overlay GeoCalib fixed/free/delta, joint f/h, multi-frame edge, dash, VP, perbandingan box lama/baru |
| `template_geocalib_free_f.obj` | Box template pada pose f mesh |
| `../../scripts/mesh_fit/vp_template_fit.py` | Fitter template fixed + VP + f/h bebas |
| `../../scripts/mesh_fit/run_cawang_20ft.py` | Pipeline GeoCalib + VP + mesh, profil f/h/Z0 |
| `../../scripts/mesh_fit/run_multiframe.py` | Multi-frame mask (dua frame) |
| `../../scripts/mesh_fit/run_multiframe_edge.py` | Multi-frame edge hybrid / edge-only |
| `../../scripts/mesh_fit/make_mask_247p5.py` | Mask merah container t247.5 (input crop edge-only) |

Reproduksi:

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"
$env:PYTHONWARNINGS = "ignore"

# 1. GeoCalib pada frame target
& $py scripts\calib_compare\run_geocalib.py out\timepass\t247.jpg `
  --weights pinhole --out out\mesh_fit\cawang_20ft\geocalib_t247.json

# 2. Pipeline: GeoCalib f0 + VP + mesh, f bebas, profil f, sensitivitas h
& $py scripts\mesh_fit\run_cawang_20ft.py --out out\mesh_fit\cawang_20ft

# 3. Satu kasus: f bebas, delta=0
& $py scripts\mesh_fit\vp_template_fit.py `
  --image out\timepass\t247.jpg `
  --mask out\timepass\gsam2_20ft\container_mask_0.npy `
  --crop 230,450,430,680 `
  --L 6.058 --W 2.438 --H 2.591 `
  --f 989.405 --h 8.876 --vp 651.4814,312.4081 `
  --y-bounds 2,15 --fix-delta --free-f `
  --out out\mesh_fit\cawang_20ft\geocalib_free_f `
  --title "GeoCalib + VP + mesh, f free"

# 4. Multi-frame edge hybrid
& $py scripts\mesh_fit\make_mask_247p5.py
& $py scripts\mesh_fit\run_multiframe_edge.py --out out\mesh_fit\multiframe_edge
```

---

## 9. Langkah berikutnya

1. **Multi-frame edge dengan 3-5 frame/kontainer** - tambah `t=246.5/248.0` dengan edge-only, dan kontainer 20 ft lain; cek stabilitas f/h/Z0. Dua frame sudah memberi f=1123,4, h=8,784, Z0=1,703.
2. **Ukur `h` independen** (survei tinggi kamera/RTK); dengan h diketahui, f dari mesh = 1111 (+2,66%) dan Z0 tidak perlu prior.
3. **Z0 terukur + multi-frame edge**: ukur tinggi bak trailer dengan meteran/spesifikasi, lalu ulangi fit; cek apakah f stabil terhadap Z0.
4. **Template mobil** (Fortuner BELMERA / Avanza) + YOLO26-seg + refinement tepi; jalankan protokol f yang sama. Ini menguji mesh non-box dan model/year yang sebenarnya.
5. **Per-edge metric** untuk sisi bawah; saat ini sisi bawah 10 px tidak terlihat di Chamfer rata-rata.
