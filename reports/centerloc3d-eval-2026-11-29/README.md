# CenterLoc3D: Evaluasi Checkpoint `checkpoint_best.pth`

**Tanggal:** 29 November 2026  
**Tujuan:** mengukur seberapa buruk box 3D dari checkpoint CenterLoc3D yang ada, sebelum dipakai untuk PnP/estimasi `f`.  
**Data:** 60 citra validasi per scene (seed 1234), CPU, batch 8.

---

## 1. Ringkasan

1. **Checkpoint belum matang:** metadata `epoch=13`, `best=1.5101`, `run_tag='full|all|b8'`. Paper CenterLoc3D memakai **100 epoch**.
2. **Deteksi 2D cukup baik:** recall terhadap objek GT **1,0**; 2D IoU rata-rata **0,80–0,88**; presisi **0,89–1,00**.
3. **Vertex 8 titik buruk:** error rata-rata **5,5–9,1 px**. Untuk mobil yang hanya 50–100 px, ini 5–18% dari ukuran objek.
4. **Box 3D tidak akurat:** overlay menunjukkan box merah sering terlalu besar/bergeser; bus dan kendaraan dekat paling buruk. Bahkan citra dengan loss terendah masih meleset.
5. **Ukuran kendaraan bukan masalah utama:** error dimensi rata-rata **4,1–8,9 cm**; yang menghancurkan box adalah error vertex/posisi.
6. **Putusan:** checkpoint ini **belum layak untuk PnP/estimasi `f`**. 2D IoU yang tinggi menipu: model tahu di mana kendaraan, tetapi tidak tahu batas 3D-nya.

---

## 2. Setup

- Checkpoint: `checkpoint_best.pth` (419 MB)
- Repo model: `C:\Users\omega\AppData\Local\Temp\opencode\CenterLoc3D_fresh`
- Script: `scripts/test_centerloc3d_ckpt.py`
- Validasi:
  - `DATA2021_scene_val.txt` — session0_center (1920×1080)
  - `DATA2021_scene_d_val.txt` — 0cam (1280×720)
  - `DATA2021_scene_e_val.txt` — 1cam (1280×720)
- 60 citra per scene, dipilih acak dengan seed 1234.
- CPU: ~5,8–6,1 detik/citra.

---

## 3. Hasil kuantitatif

| Scene | n citra | Objek GT | Vertex error | Size error | Center error | Recall GT | 2D IoU | IoU≥0,5 | Presisi | Loss median | Loss p90 | Loss max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| session0_center | 60 | 231 | **9,12 px** | 0,089 m | 2,03 px | 1,00 | 0,816 | 0,983 | 0,892 | 7,13 | 23,40 | 43,98 |
| 0cam | 60 | 185 | **5,52 px** | 0,045 m | 0,78 px | 1,00 | 0,877 | 1,000 | 0,979 | 5,13 | 10,99 | 19,09 |
| 1cam | 60 | 84 | **5,62 px** | 0,041 m | 0,59 px | 1,00 | 0,802 | 1,000 | 1,000 | 5,77 | 12,91 | 17,62 |

Catatan:

- **Recall** diukur terhadap objek GT: setiap objek GT harus punya peak heatmap dalam radius 4 sel. Ini bukan recall deteksi bebas.
- **2D IoU** dihitung dari delapan vertex prediksi vs GT; nilainya tinggi karena box 2D memang hampir benar.
- **Vertex error** adalah jarak rata-rata 8 titik prediksi ke 8 titik GT dalam piksel.
- **Size error** adalah mean absolute error `L/W/H` dalam meter.
- **Loss p90** untuk session0_center **23,4** dan 7/60 citra >20; ini outlier besar, bukan noise kecil.

---

## 4. Bukti visual

Overlay: GT hijau, prediksi merah.

- `out/centerloc3d_test/overlays/ac_worst1.jpg` — session0_center, loss 43,98: box mobil bawah jauh terlalu besar dan bergeser.
- `out/centerloc3d_test/overlays/d_worst1.jpg` — 0cam, loss 19,09: box bus dan mobil tidak mengikuti bodi.
- `out/centerloc3d_test/overlays/e_worst1.jpg` — 1cam, loss 17,62: box bus terlalu tinggi/lebar; mobil kecil bergeser.
- `out/centerloc3d_test/overlays/ac_best.jpg`, `d_best.jpg`, `e_best.jpg` — citra dengan loss terendah; box masih belum rapi.

Pola yang terlihat:

- Model **menemukan** kendaraan (2D center bagus).
- Model **gagal** menempatkan 8 vertex dengan benar; box 3D melebar/miring.
- Bus dan kendaraan dekat paling buruk; mobil jauh relatif lebih baik karena ukurannya kecil di gambar.
- Box merah bisa menutupi area jauh di luar bodi; ini bukan sekadar false positive, karena terjadi pada objek yang cocok dengan GT.

---

## 5. Diagnosis

1. **Undertrained.** Epoch 13 dari 100. Loss masih 5–23; paper melaporkan model 100 epoch. Box yang buruk adalah konsekuensi langsung.
2. **Regresi 8 vertex lebih sulit daripada deteksi 2D.** 2D IoU 0,80–0,88 terlihat baik, tetapi error 5–9 px per vertex cukup untuk merusak 3D box, terutama pada objek dekat.
3. **Representasi lokal, bukan world-space.** CenterLoc3D hanya memprediksi 8 vertex 2D + dimensi; tidak ada posisi/orientasi 3D. Box 3D baru didapat setelah PnP. Error vertex langsung menjadi error pose 3D.
4. **Bus/truk kurang terwakili.** Trainval SVLD: 37.611 Car vs 1.166 Bus dan 700 Truck. Model lebih buruk pada bus/truk.
5. **session0_center paling berat.** Resolusi 1920×1080, lebih banyak objek, dan 7/60 citra dengan loss >20. Error vertex 9,12 px (0,47% lebar gambar) sedikit lebih buruk dari 0cam/1cam (~0,43%), tetapi outlier-nya jauh lebih besar.
6. **Checkpoint bukan pretrained resmi.** Repo CenterLoc3D tidak merilis bobot; `checkpoint_best.pth` ini hasil training sendiri yang belum converged.

---

## 6. Implikasi untuk `f`

- Jangan pakai box dari checkpoint ini untuk PnP `f`. Vertex error 5–9 px akan menghasilkan error `f`/pose yang besar dan tidak stabil.
- 2D IoU yang tinggi **bukan** jaminan box 3D layak. Yang dibutuhkan untuk PnP adalah vertex yang akurat, bukan hanya letak kendaraan.
- Untuk `f` sekarang, tetap pakai:
  - 3D box GT world-space (batas atas 0,2%),
  - kontainer/objek known-size (Cawang 20 ft −0,2%),
  - spesifikasi kamera/lensa,
  - atau anotasi manual 8 sudut/5 titik.

---

## 7. Langkah berikutnya

1. **Latih CenterLoc3D sampai ~100 epoch** (paper), bukan 13; monitor `vertex_err_px`, `reproj`, dan 3D box, bukan hanya loss total.
2. **Evaluasi per objek:** 3D IoU, error posisi (m), error yaw, error dimensi; jangan berhenti di 2D IoU.
3. **Coba pretrained roadside:** BEVHeight++/CoBEV (GPU) sebagai pembanding. Keduanya butuh `K`, jadi bukan sumber `f` independen.
4. **Jika f dibutuhkan sekarang:** pakai anchor/manual annotation, bukan checkpoint ini.
5. **Jika tetap ingin memakai CenterLoc3D:** gunakan multi-box PnP (10–30 box per scene) setelah model cukup akurat; satu box lokal tetap ambigu.

---

## 8. Reproduksi

```powershell
py scripts\test_centerloc3d_ckpt.py ^
  --ckpt checkpoint_best.pth ^
  --val-txt out\centerloc3d\DATA2021_scene_val.txt ^
  --n 60 --batch 8 --device cpu ^
  --out out\centerloc3d_test\scene_ac

py scripts\test_centerloc3d_ckpt.py ^
  --ckpt checkpoint_best.pth ^
  --val-txt out\centerloc3d\DATA2021_scene_d_val.txt ^
  --n 60 --batch 8 --device cpu ^
  --out out\centerloc3d_test\scene_d

py scripts\test_centerloc3d_ckpt.py ^
  --ckpt checkpoint_best.pth ^
  --val-txt out\centerloc3d\DATA2021_scene_e_val.txt ^
  --n 60 --batch 8 --device cpu ^
  --out out\centerloc3d_test\scene_e
```

Overlay:

```powershell
py scripts\overlay_centerloc3d_ckpt.py --line out\centerloc3d\DATA2021_scene_val.txt --index 212 --out out\centerloc3d_test\overlays\ac_worst1.jpg
py scripts\overlay_centerloc3d_ckpt.py --line out\centerloc3d\DATA2021_scene_d_val.txt --index 95 --out out\centerloc3d_test\overlays\d_worst1.jpg
py scripts\overlay_centerloc3d_ckpt.py --line out\centerloc3d\DATA2021_scene_e_val.txt --index 205 --out out\centerloc3d_test\overlays\e_worst1.jpg
```

Artefak:

- `out/centerloc3d_test/scene_ac/report.json`
- `out/centerloc3d_test/scene_d/report.json`
- `out/centerloc3d_test/scene_e/report.json`
- `out/centerloc3d_test/*/images.csv`
- `out/centerloc3d_test/overlays/*.jpg`
- `reports/centerloc3d-eval-2026-11-29/report_*.json` — salinan ringkasan.
- `reports/centerloc3d-eval-2026-11-29/images_*.csv` — salinan per citra.
- `reports/centerloc3d-eval-2026-11-29/summary.csv` — tabel ringkas.

---

## 9. Putusan

**Checkpoint CenterLoc3D epoch 13 belum akurat untuk box 3D.** Deteksi 2D-nya cukup baik, tetapi vertex 8 titik dan box 3D-nya belum layak untuk PnP/estimasi `f`. Latih lebih lama atau gunakan pretrained roadside lain; untuk `f` sekarang, pakai anchor/box GT/manual annotation.
