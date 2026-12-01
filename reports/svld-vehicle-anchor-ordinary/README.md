# SVLD-3D: Uji Vehicle Height Anchor (1 Des 2026)

**Pertanyaan:** apakah metode anchor tinggi kendaraan yang tervalidasi di Cawang bisa diuji dan bekerja di SVLD-3D?

**Jawaban singkat:** **Bisa diuji, dan geometri `h`-nya bekerja.** Dengan 8 sudut GT, `h` error median **1,40%**, p90 **4,66%**, **91,3%** lulus <5%. Tetapi dengan keypoint UrbanOmniDetect-2 zero-shot, error melonjak ke **+13,8%** (p90 27,8%); hanya **38/228** lulus. Jadi bottleneck-nya persepsi keypoint, bukan formula `h`.

---

## 1. Data dan batas GT

- SVLD test set: **2.237 citra, 8.142 objek**; 7.396 Car, 745 Bus, 1 Truck.
- 5 scene: `0cam`, `1cam`, `session0_centre`, `session0_right`, `session6_right`.
- Kalibrasi XML berisi **f, fi (pitch), theta (yaw), h**. **Tidak ada roll**; model kamera SVLD memakai roll=0. Jadi roll tidak bisa diklaim sebagai GT.
- `veh_size` SVLD adalah **preset**, bukan pengukuran fisik per kendaraan. Uji dengan H preset adalah uji geometri, bukan uji prior tinggi dunia nyata.
- Armada SVLD didominasi mobil rendah: H median **1,48 m**; hanya **3,8%** Car dengan H ≥1,70 m. One-class tall MPV tidak berlaku di SVLD.

---

## 2. Uji A: 8 sudut GT + H per objek

Input: 8 sudut `vertex2d` GT, H dari `veh_size`, f/pitch/yaw GT. Ruler memakai face dengan roof peak (top edge paling tinggi), lalu:

```text
h_est = H * (v_ground - v_horizon) / (v_ground - v_roof)
v_horizon = cy - f * tan(pitch)
```

Filter: Car, bbox ≥40 px, di dalam frame, `h_px` ≥20, `v_ground > v_horizon`. Diperoleh **7.350 objek**.

| Scene | n | Median error | p90 | Lulus <5% | h estimate | h GT | Error h |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0cam | 3.098 | +1,00% | 1,35% | 100% | 7,427 | 7,353 | +1,01% |
| 1cam | 1.609 | +2,50% | 8,99% | 69,6% | 7,345 | 7,166 | +2,50% |
| session0_centre | 908 | +2,42% | 3,62% | 99,8% | 10,364 | 10,119 | +2,42% |
| session0_right | 1.132 | +1,23% | 2,10% | 100% | 8,170 | 8,071 | +1,23% |
| session6_right | 603 | +3,79% | 6,10% | 75,8% | 8,434 | 8,126 | +3,79% |
| **Overall** | **7.350** | **+1,40%** | **4,66%** | **91,3%** | — | — | — |

### 2.1 Efek jarak

| Jarak | n | Median error | p90 | Lulus <5% |
|---|---:|---:|---:|---:|
| <20 m | 174 | +11,03% | 14,12% | 0% |
| 20–35 m | 491 | +6,09% | 7,90% | 17,1% |
| 35–50 m | 1.092 | +3,18% | 4,70% | 95,0% |
| 50–80 m | 3.726 | +1,29% | 2,66% | 99,97% |
| >80 m | 1.867 | +0,61% | 1,87% | 100% |

**Baca:** rasio rear-face sangat akurat di >50 m, masih ~3% di 35–50 m, tetapi bias positif besar di <35 m. Ini keterbatasan rasio sederhana pada kendaraan dekat/miring; perlu gating jarak atau full projection model untuk jarak dekat.

---

## 3. Uji B: UrbanOmniDetect-2 zero-shot

Sample: **50 citra** (10 per scene), **229 GT Car**, UrbanOmniDetect-2 v2-S, `imgsz=1280`, conf 0,10. Deteksi dicocokkan ke GT dengan IoU ≥0,3 dan filter area ratio 0,5–2,0.

- Match rate: **228/229 (99,6%)**.
- Keypoint “valid” (8 titik conf ≥0,25): **228/228**.
- Tetapi akurasi `h` buruk.

### 3.1 Hasil `h`

| Sumber | n | Median error | p90 | Lulus <5% |
|---|---:|---:|---:|---:|
| Keypoint UrbanOmni + H per objek | 228 | **+13,77%** | 27,78% | **38/228 (16,7%)** |
| Keypoint UrbanOmni + H=1,50 | 228 | +15,15% | 28,53% | 18/228 (7,9%) |
| UrbanOmni top + bbox bottom deteksi + H per objek | 228 | -9,15% | 20,33% | 61/228 (26,8%) |
| UrbanOmni top + bbox bottom GT + H per objek | 228 | -7,69% | 20,18% | 63/228 (27,6%) |
| **GT 8 sudut pada 227 objek yang sama** | 227 | **+2,21%** | **4,79%** | **207/227 (91,2%)** |

**Baca:** pada objek yang sama, GT corner memberi 2,21%, UrbanOmni memberi 13,77%. Jadi formula `h` benar; **keypoint UrbanOmni tidak cukup akurat** di SVLD. Confidence keypoint tinggi (≥0,99) tidak berarti akurat.

### 3.2 Per scene

| Scene | n matched | GT-corner h | GT-corner error | UrbanOmni h | UrbanOmni error |
|---|---:|---:|---:|---:|---:|
| 0cam | 30 | 7,427 | +1,00% | 7,954 | +8,17% |
| 1cam | 26 | 7,412 | +3,43% | 7,954 | +10,99% |
| session0_centre | 58 | 10,354 | +2,32% | 12,329 | +21,85% |
| session0_right | 60 | 8,171 | +1,24% | 9,418 | +16,68% |
| session6_right | 53 | 8,426 | +3,69% | 8,518 | +4,82% |

**Penyebab utama:** keypoint bawah UrbanOmni sering berada di bemper, bukan kontak ban. Mengganti bottom dengan bbox bottom mengurangi bias, tetapi keypoint atas juga belum presisi; error tetap 9–20%.

**Visual:** `out/svld_vehicle_anchor/box_gt_vs_urbanomni_zoom.png` (6 contoh) dan `box_gt_vs_urbanomni.png` (20 contoh). Box 2D merah UrbanOmni rapat ke bodi; box hijau GT adalah proyeksi box 3D sehingga sering lebih besar/offset. Keypoint kuning UrbanOmni ada di bodi yang terlihat, tetapi tidak di sudut box GT. IoU box 2D median **0,874** (p10 0,771; semua >0,5), jadi detektor 2D bagus; keypoint 8-corner yang bermasalah.

Overlay: `out/svld_vehicle_anchor/overlays/`.

---

## 4. f/pose: sudah diuji terpisah, tetap bottleneck

Uji `f`/pose SVLD sebelumnya:

| Metode | Lulus f <5% |
|---|---:|
| GeoCalib | 20/100 |
| AnyCalib | 6/100 |
| Fusion Geo+Any | 17/100 |
| VP + f GT | 95/100 pose |
| VP + f GeoCalib | 47/100 pose |

Jadi pipeline lengkap `GeoCalib + AnyCalib + median VP + vehicle h` akan gagal di `f` pada SVLD, bukan di `h`. Untuk menguji `h`, GT f/pitch/yaw dipakai sebagai input. Roll tidak diuji karena tidak ada GT.

---

## 5. Putusan

1. **Formula `h` tervalidasi di SVLD** dengan 8 sudut GT: median 1,40%, p90 4,66%, 91,3% lulus <5% pada 7.350 mobil.
2. **Batas jarak nyata:** <35 m bias +6–11%; >50 m <1,3%. Untuk Cawang (~30 m), hasil −1,9% adalah kasus bagus, bukan jaminan.
3. **Persepsi keypoint adalah bottleneck.** UrbanOmni zero-shot hanya 16,7% lulus; GT corner 91,2% pada objek yang sama. Perlu keypoint detector yang lebih baik, fine-tune, atau anotasi manual.
4. **f/pose tidak bisa digantikan kendaraan.** f GeoCalib/AnyCalib gagal di SVLD; VP dengan GT f kuat, tetapi f estimasi tetap bottleneck.
5. **Roll tidak ada GT** di SVLD. Jangan klaim roll dari dataset ini.
6. **One-class tall tidak berlaku** di SVLD: H median 1,48 m, hanya 3,8% ≥1,70 m.

**Rekomendasi:** pakai SVLD sebagai benchmark `h` geometry (Test A) dan sebagai stress-test persepsi (Test B), bukan sebagai bukti full auto-calibration. Untuk produksi, keypoint harus <3 px; UrbanOmni zero-shot belum memenuhi.

---

## 6. Vertical VP dari box kendaraan

**Ide:** setiap box 8 sudut punya 4 edge vertikal. Semua edge vertikal dalam satu scene harus bertemu di **vertical VP**. Fit VP per frame, ambil median antar-frame, lalu gabungkan dengan road VP:

```text
f^2 = -[(u_road-cx)(u_vert-cx) + (v_road-cy)(v_vert-cy)]
```

### 6.1 GT boxes (batas atas geometri)

| Scene | Frame | Vertical VP median | f estimate | f GT | Error |
|---|---:|---:|---:|---:|---:|
| 0cam | 945 | (671, 28.940) | 3.472 | 3.744 | **-7,27%** |
| 1cam | 792 | (633, 3.539) | 1.121 | 1.142 | -1,82% |
| session0_centre | 183 | (991, 16.333) | 2.829 | 2.878 | -1,70% |
| session0_right | 204 | (991, 27.792) | 4.206 | 3.994 | +5,32% |
| session6_right | 113 | (988, 12.759) | 3.337 | 3.384 | -1,39% |

**3/5 scene <5%**, median absolut ~1,8%. Ini membuktikan geometrinya benar: vertical VP dari box GT + road VP bisa mendekati f. Tetapi 0cam dan session0_right masih di luar 5%. Road VP yang dipakai adalah titik pertama `vanishPoints`; f juga sensitif terhadap error road VP.

### 6.2 UrbanOmni boxes (persepsi nyata)

| Scene | f estimate | f GT | Error |
|---|---:|---:|---:|
| 0cam | 5.082 | 3.744 | **+35,8%** |
| 1cam | 1.731 | 1.142 | **+51,6%** |
| session0_centre | 12.024 | 2.878 | **+317,8%** |
| session0_right | invalid | 3.994 | per-frame median +747% |
| session6_right | 8.479 | 3.384 | **+150,5%** |

Per-frame vertical VP UrbanOmni sangat liar: `v` berkisar dari **-1,7 juta** sampai **+4 juta** piksel. Median antar-frame tidak menyelamatkan karena setiap frame sudah ill-conditioned.

**Kenapa:** vertical VP berada sangat jauh di luar gambar (v 12.000–30.000 px untuk GT; bisa jauh lebih ekstrem untuk keypoint noisy). Interseksi garis vertikal pendek (50–100 px) dengan error 2–3 px menggeser VP ribuan piksel. Median hanya membantu kalau estimasi per frame tidak bias; di sini bias dan outliernya besar.

### 6.3 Putusan

1. **Secara teori bisa**, dan GT box membuktikannya (3/5 <5%).
2. **Dengan UrbanOmni zero-shot belum bisa**: +36% s/d +318%, bahkan invalid.
3. Banyak frame + median **tidak cukup** karena VP-nya jauh dan estimasi per frame tidak stabil.
4. Untuk f dari vertical VP, keypoint harus jauh lebih akurat (sub-piksel) atau edge vertikal lebih panjang/manual.
5. Untuk sekarang, f tetap dari fusi GeoCalib+AnyCalib/kontainer/dash; vertical VP dari box adalah jalur riset, bukan solusi produksi.

---

## 7. Bundle multi-kendaraan: GT vs UrbanOmni

**Metode:** 20 Car per scene, pose kamera `phi/theta` dan `h` di-fix dari GT, dimensi L/W/H known per objek. Yang dicari: `f` + `(X,Y,yaw)` per kendaraan, lewat grid search `f` dan least-squares pose per objek. Dibandingkan dua sumber corner:

- **GT**: 8 sudut `vertex2d` SVLD.
- **UrbanOmni**: 8 keypoint prediksi; urutan sudut diselaraskan ke GT dengan cyclic shift (hanya korespondensi, bukan petunjuk `f`).

### 7.1 Hasil

| Scene | GT bundle f | Error | UrbanOmni f | Error |
|---|---:|---:|---:|---:|
| 0cam | 3.755 | **+0,30%** | 3.090 | -17,46% |
| 1cam | 1.000 | -12,45% | 955 | -16,39% |
| session0_centre | 2.510 | -12,79% | 2.310 | -19,74% |
| session0_right | 3.710 | -7,12% | 3.310 | -17,13% |
| session6_right | 3.400 | **+0,47%** | 3.290 | **-2,79%** |

- **GT bundle: 2/5 <5%** (0cam, session6_right). 1cam/session0_centre/session0_right minimum-nya lebih rendah; 1cam bahkan mentok di batas bawah grid (1.000 px). Artinya dengan 20 objek itu, `f` belum cukup teridentifikasi—bukan karena solver, tapi geometri/objeknya.
- **UrbanOmni bundle: 1/5 <5%** (session6_right), dan 4 scene lain bias **-16% s/d -20%**. Arah biasnya konsisten: `f` terlalu rendah.
- Jadi bundle **bisa** menghasilkan `f`, tetapi dengan UrbanOmni hasilnya sistematis salah. Error keypoint diserap ke `f`/pose.

### 7.2 Kenapa

- Bundle dengan GT corner membuktikan matematikanya bisa benar (0cam +0,3%, s6r +0,5%). Tapi tidak semua scene punya geometri/objek yang cukup untuk memisahkan `f` dari jarak.
- UrbanOmni keypoint punya bias sistematis (bottom di bemper, bukan kontak ban). Bundle tidak bisa membedakan bias ini dari perubahan `f`.
- `veh_size` SVLD adalah preset; dipakai sama untuk GT dan UrbanOmni, jadi bukan penyebab utama perbedaan. Perbedaan utama tetap kualitas corner.
- Residual kecil bukan jaminan `f` benar; optimizer bisa menggeser pose/jarak kendaraan.

### 7.3 Putusan

1. **Bundle multi-kendaraan bukan solusi `f` saat ini** dengan UrbanOmni zero-shot.
2. GT corner hanya 2/5 <5%; perlu pemilihan objek/depth diversity yang lebih baik, dan validasi per scene.
3. Kalau tetap mau bundle: pakai 8 corner akurat (manual/fine-tune), fix dimensi ke prior kelas, known `h` bila ada, robust loss, dan validasi ke GT f/kontainer.
4. Jangan pakai UrbanOmni bundle untuk `f` produksi; box 2D-nya bagus, 8-corner-nya belum.

---

## 8. Tool refine 8 corner manual

**Bisa.** Tool: `scripts/calib_compare/refine_urbanomni_box.py`.

- mulai dari 8 keypoint UrbanOmni,
- drag titik yang salah; `a` snap ke edge Canny terdekat, `r` reset, `s` simpan,
- `--gt-bbox x1,y1,x2,y2` untuk memilih kendaraan target,
- `--no-gui` untuk ekspor corner awal,
- output `out/svld_vehicle_anchor/refined/<image>_refined.json`.

Bundle sudah bisa membaca hasil refine:

```text
py scripts/calib_compare/test_svld_bundle_f.py --mode urbanomni \
   --refined-dir out/svld_vehicle_anchor/refined --refined-only
```

Alur pilot: refine 10 kendaraan di 0cam + 10 di session6_right, lalu jalankan bundle `--refined-only`. Target: `f` <5% di dua scene itu. Kalau manual 8-corner belum bisa, berarti masalahnya bukan hanya keypoint.

---

## 9. Refine dengan median road VP

**Uji pertama:** 16 objek (0cam + session6_right, satu objek per citra). 8 corner UrbanOmni dioptimasi dengan:

- data term ke corner UrbanOmni,
- shape term (panjang 12 edge),
- road VP term pada 4 edge panjang,
- **tanpa constraint vertikal**.

| Metrik | Sebelum | Sesudah |
|---|---:|---:|
| Corner error vs GT (median) | 11,9 px | **17,1 px** |
| `h` error absolut (median) | 13,5% | **14,2%** |
| `h` p90 | 25,1% | 27,5% |

Beberapa objek membaik (mis. 0cam 004499: h +12,8% → +4,0%), tetapi overall **memburuk**.

**Kenapa:**

- Tidak semua kendaraan sejajar jalan; ada yang parkir/miring/belok. Road VP dipaksakan ke semua edge panjang, sehingga box yang awalnya benar justru diputar.
- Road VP hanya mengunci satu arah; edge vertikal (sumber `h`) tidak dikoreksi.
- Shape term + VP weight bisa mendistorsi corner; tuning belum tentu menyelamatkan.

**Putusan:** median road VP saja **belum cukup** untuk refine otomatis. Perlu:
1. filter kendaraan yang edge panjangnya sudah dekat road VP (mis. <10°),
2. constraint vertikal (vertical VP/pose) untuk tinggi,
3. atau fit 3D box dengan dimensi + kamera, bukan 2D corner bebas.

### 9.1 V2: filter alignment + vertical VP GT

Saya coba lagi dengan:
- filter sudut edge panjang ke road VP,
- vertical VP dihitung dari pose kamera GT,
- bobot VP vertikal 20.000.

| Max angle | Lolos | Corner sebelum → sesudah | h error sebelum → sesudah |
|---:|---:|---:|---:|
| 12° | 2/16 | 11,3 → **28,7 px** | 17,5% → **21,3%** (1 invalid) |
| 30° | 11/16 | 12,0 → **34,8 px** | 13,6% → **26,2%** (5 invalid) |

**Tetap gagal.** Optimasi 2D corner dengan VP jauh tidak stabil: corner terdorong puluhan piksel, beberapa `h` menjadi invalid. Filter 12° hanya menyisakan 2 objek; filter 30° menyisakan 11 tetapi box-nya rusak.

**Bacaan:** roadmap “refine 2D corner bebas dengan VP” bukan arah yang tepat. Kalau mau refine otomatis, harus **fit 3D box/PnP** dengan dimensi, ground plane, dan kamera—bukan menggeser 8 corner 2D dengan constraint VP yang jauh.

---

## 10. Mask + cuboid fit

**Ide:** pakai segmentasi kendaraan sebagai bukti piksel, lalu fit 3D cuboid dengan dimensi known + ground plane + kamera. Ini upper-bound pilot: kamera memakai GT, jadi `h` tidak independen; metrik yang bermakna adalah corner error dan mask IoU.

**Setup:** 16 objek (0cam + session6_right), UrbanOmni sebagai inisialisasi, YOLO-seg mask, known L/W/H, GT f/phi/theta/h. Optimasi pose `(X,Y,yaw)` untuk memaksimalkan mask IoU + tetap dekat UrbanOmni.

| Metrik | Sebelum | Sesudah |
|---|---:|---:|
| Corner error vs GT (median) | 11,9 px | **10,0 px** |
| Corner p90 | 18,7 px | 19,1 px |
| Mask IoU (median) | 0,663 | **0,703** |

Beberapa objek membaik besar:
- `0cam 007934`: 11,8 → **2,5 px**
- `0cam 004499`: 8,3 → **5,4 px**
- `0cam 005224`: 19,3 → **11,8 px**

Tapi ada yang memburuk:
- `0cam 005639`: 16,7 → **23,1 px**
- `session6_right 008251`: 5,7 → **9,9 px**

**Baca:** mask + cuboid fit **bisa** memperbaiki sebagian box, tetapi siluet hanya mengunci kontur luar. Corner tersembunyi/inner tetap ambigu, dan corner prior UrbanOmni menahan perubahan. Median hanya turun ~1,9 px—belum cukup untuk `f`/`h`.

**Langkah berikutnya kalau mau lanjut:**
1. Tambah edge/line term (Canny/LSD) untuk edge dalam, bukan hanya contour mask.
2. Multi-frame: fit box yang sama di beberapa frame; rata-ratakan pose.
3. Biarkan `h`/`f` sebagai parameter global—bukan GT—lalu validasi ke GT.
4. Bandingkan dengan manual 8-corner; manual masih lebih kuat.

---

## 11. Berkas

- `scripts/calib_compare/test_svld_vehicle_anchor.py` — parser, uji oracle, uji UrbanOmni, overlay.
- `out/svld_vehicle_anchor/oracle_summary.json` — ringkasan 8 sudut GT.
- `out/svld_vehicle_anchor/oracle_rows.csv` — 7.350 baris per objek.
- `out/svld_vehicle_anchor/urbanomni_summary.json` — ringkasan 50 citra.
- `out/svld_vehicle_anchor/urbanomni_rows.csv` — 229 baris per objek.
- `out/svld_vehicle_anchor/matched_gtcorner_summary.json` — GT corner pada subset yang sama.
- `out/svld_vehicle_anchor/svld_vehicle_anchor_summary.png` — plot per scene, jarak, histogram.
- `out/svld_vehicle_anchor/overlays/` — overlay GT vs deteksi vs keypoint.
- `scripts/calib_compare/test_svld_vertical_vp.py` — vertical VP dari box GT/UrbanOmni.
- `out/svld_vehicle_anchor/vertical_vp_gt.json` — hasil vertical VP dari 8 sudut GT.
- `out/svld_vehicle_anchor/vertical_vp_urbanomni.json` — hasil vertical VP dari keypoint UrbanOmni.
- `scripts/calib_compare/make_svld_box_compare.py` — contact sheet GT vs UrbanOmni.
- `out/svld_vehicle_anchor/box_gt_vs_urbanomni.png` — 20 contoh.
- `out/svld_vehicle_anchor/box_gt_vs_urbanomni_zoom.png` — 6 contoh zoom.
- `scripts/calib_compare/test_svld_bundle_f.py` — bundle `f` + pose per kendaraan, GT vs UrbanOmni.
- `out/svld_vehicle_anchor/bundle_f_summary.json` — hasil 5 scene, dua mode.
- `scripts/calib_compare/refine_urbanomni_box.py` — editor 8 corner manual + auto-snap.
- `out/svld_vehicle_anchor/refined/` — JSON corner hasil refine (gitignored).
- `scripts/calib_compare/refine_boxes_median_vp.py` — refine otomatis dengan median road VP.
- `out/svld_vehicle_anchor/median_vp_refine/median_vp_refine_results.json` — hasil pilot 16 objek.
- `scripts/calib_compare/refine_boxes_median_vp_v2.py` — filter alignment + vertical VP GT.
- `out/svld_vehicle_anchor/median_vp_refine_v2/median_vp_refine_v2_results.json` — hasil v2.
- `scripts/calib_compare/refine_boxes_mask_cuboid.py` — mask + 3D cuboid fit.
- `out/svld_vehicle_anchor/mask_cuboid_refine/mask_cuboid_refine_results.json` — hasil pilot.
