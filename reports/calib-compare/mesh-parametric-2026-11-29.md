# Mesh Generik vs Parametrik untuk Anchor `f`

**Tanggal:** 29 November 2026  
**Tujuan:** menguji apakah mesh 3D sederhana bisa dipakai untuk anchor `f` di CCTV, dan apakah bentuk mesh harus mirip kendaraan.

**Data:** BELMERA t=30, 1280×720; Toyota Fortuner 2016–2020; dash fit `f=1101,09`, pitch `11,803°`, yaw `0,122°`, `h=8,220` (f dash underdetermined).

---

## 1. Mesh generik CC0

- **Sumber:** Quaternius SUV, Public Domain (CC0), `poly.pizza`.
- **Mesh:** 6.294 vertex; extents `2,111 × 1,528 × 4,209` (model unit).
- **Perlakuan:** scale ke L/W/H Fortuner `4,795 / 1,855 / 1,835 m`.
- **Hasil proporsi setelah scaling:**
  - Wheelbase **2,925 m** vs Fortuner **2,745 m** → **+6,6%**
  - Front track **1,473 m** vs 1,540 m → **−4,3%**
  - Rear track **1,615 m** vs 1,555 m → **+3,9%**
- **Overlay:** hull silhouette vs bbox kendaraan RMS **7,6 px**; mesh hanya menutupi kendaraan secara kasar.
- **Implikasi:** keypoint roda dari mesh generik membawa bias `f` sekitar **6%**; tidak layak untuk gate 5%.

## 2. Mesh parametrik sederhana

- **Bentuk:** body box + 4 roda; parameter L/W/H, wheelbase, track, overhang, roof height.
- **Set ke Fortuner:** L/W/H `4,795/1,855/1,835`; wheelbase `2,745`; track `1,540/1,555`; overhang `0,990/1,060`.
- **Fit silhouette ke bbox kendaraan** dengan `f=1101`:
  - Hull bbox `397,5 / 469,0 / 525,6 / 669,9`
  - Bbox kendaraan `404,6 / 525,1 / 518,7 / 645,3`
  - RMS **31 px**
- **Penyebab:** box 3D lebih tinggi/lebar dari bbox; sudut box 3D berada di ruang kosong, sedangkan bbox hanya bagian kendaraan yang terlihat. Ini bukan masalah mesh.
- **Implikasi:** mesh simple **tidak cocok** untuk fit silhouette/bbox; tetapi cukup untuk **keypoint PnP** selama L/W/H, wheelbase, track, overhang, dan roof height benar.

## 3. Kesimpulan

1. **Bentuk mesh tidak perlu mirip** untuk keypoint PnP/3D box; yang penting posisi metrik roda, atap, dan sudut box.
2. **Mesh generik fixed-shape tidak cukup**; wheelbase/track-nya bisa meleset beberapa persen dan membiaskan `f`.
3. **Mesh simple jangan dipakai untuk fit silhouette/bbox**; bbox bukan proyeksi box 3D. Gunakan keypoint atau box 8 sudut.
4. **Bottleneck tetap 2D keypoint/3D box**, bukan solver PnP. Untuk `f` yang bisa dipertanggungjawabkan: anotasi manual keypoint/8 sudut, atau 3D detector; gate `|Δf|<5%` + RMS.

## 4. Artefak

- `out/mesh_test/quaternius_suv.glb` — mesh generik CC0 (ignored)
- `out/mesh_test/suv_mesh_overlay.png` — overlay mesh generik (ignored)
- `out/mesh_test/fortuner_parametric.glb` — mesh parametrik (ignored)
- `out/mesh_test/parametric_overlay.png` — overlay mesh parametrik (ignored)
- `scripts/calib_compare/mesh_generic_overlay.py`
- `scripts/calib_compare/mesh_parametric_overlay.py`

Jalankan dari root repo (butuh `trimesh`); skrip menulis ke `out/mesh_test/`.
