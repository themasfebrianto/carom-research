# Body-Only W: Uji pada Beberapa Kendaraan Cawang

**Tanggal:** 2 Desember 2026  
**Pertanyaan:** kalau deteksi difokuskan ke body saja, apakah W jadi lebih akurat?  
**Kamera:** dash fit Cawang `f=1082,58`, pitch `2,432°`, yaw `0,271°`, `h=8,876 m`.

> **Update 2 Des 2026:** validasi diperluas ke 23 instance SUV/MPV dengan body width pabrik. Hasilnya: body-only W akurat (<2,5%) hanya pada pandangan depan/belakang yang bersih; pada frame 3/4 atau mask parsial, W bisa *underestimate* 5–27%. Lihat `reports/suv-w-2026-12-02/README.md`.

---

## 1. Ringkasan

1. **Sumber mask lebih menentukan daripada post-processing.** Mobil Cawang t=0 yang sama:
   - mask GrabCut/whole-object → **W 1,868 m** (overall, termasuk spion);
   - mask YOLO-seg → **W 1,699 m** (body, mendekati 1,73 m).
2. **Dua instance Avanza/Mobilio-class dengan YOLO-seg:**
   - t0_14: **W 1,699 m** vs body 1,73 → **−1,8%**
   - t120_2: **W 1,726 m** vs body 1,73 → **−0,2%**
3. **Step-clipping spion tidak konsisten.** Pada mask YOLO yang sudah body-like, cleaner no-op. Pada mask yang punya lobe, cleaner bisa over-clip (t0_16: 1,841 → 1,620) atau hanya sedikit (t480_4: 1,864 → 1,793).
4. **Tall car/SUV lain:** W 1,84–2,02 m. Plausibel untuk SUV/MPV body 1,80–1,95 m, tetapi belum ada GT per kendaraan; t570_13 2,023 m bisa SUV besar atau masih overall.
5. **Kesimpulan:** body-only W efektif kalau mask-nya memang body-only (YOLO-seg/body segmentation). Offset atau clipping spion bukan solusi utama.

---

## 2. Metode

- 6 frame Cawang probe: t=0, 120, 240, 360, 480, 570.
- YOLO26s-seg, `imgsz=1280`, `conf=0.3`; ambil car/truck/bus dengan tinggi ≥45 px, tidak terpotong.
- 8 tall car dipilih (hpx 69–99).
- Fit box `(X,Y,yaw,L,W)` dengan H=1,70 m, alas `Z=0`, IoU siluet.
- Dua varian: mask YOLO mentah vs `clip_mirror_steps` (thresh 4 px, run 15 baris).
- Seed 0–1; pilih solusi IoU tertinggi.

---

## 3. Hasil

| Tag | t | hpx | removed px | W raw | W body | Δ | IoU raw | IoU body | Catatan |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| t0_14 | 0 | 97 | 0 | **1,699** | 1,699 | 0,000 | 0,953 | 0,953 | Avanza/Mobilio; body 1,73 |
| t0_16 | 0 | 89 | 266 | 1,841 | 1,620 | 0,222 | 0,929 | 0,916 | over-clip |
| t120_2 | 120 | 99 | 0 | **1,726** | 1,726 | 0,000 | 0,959 | 0,959 | Avanza/Mobilio; body 1,73 |
| t240_7 | 240 | 69 | 393 | 1,311 | 1,484 | −0,173 | 0,904 | 0,827 | kecil/terpotong |
| t360_10 | 360 | 74 | 0 | 1,891 | 1,891 | 0,000 | 0,910 | 0,910 | tall car |
| t480_4 | 480 | 76 | 109 | 1,864 | 1,793 | 0,071 | 0,893 | 0,882 | tall car |
| t570_13 | 570 | 95 | 0 | 2,023 | 2,023 | 0,000 | 0,938 | 0,938 | SUV/MPV besar? |
| t570_18 | 570 | 70 | 0 | 1,881 | 1,881 | 0,000 | 0,922 | 0,922 | tall car |

---

## 4. Perbandingan sumber mask (mobil t=0 yang sama)

| Mask | W | IoU | Catatan |
|---|---:|---:|---|
| GrabCut/UrbanOmni whole-object | **1,868 m** | 0,919 | Termasuk spion/overall |
| YOLO-seg | **1,699 m** | 0,953 | Body-like |
| Body 1,73 m | — | — | Referensi |

**Bacaan:** perbedaan 17 cm bukan offset acak; itu perbedaan **objek yang disegmentasi**. YOLO-seg sudah memberi body width yang dekat; GrabCut/UrbanOmni memberi overall.

---

## 5. Putusan

- **Efektif untuk body W:** gunakan mask body-only (YOLO-seg/body segmentation) dan fit W dengan anchor yang sama.
- **Tidak efektif sebagai solusi utama:** step-clipping spion pada mask arbitrary; hasilnya bisa no-op atau over-clip.
- **Untuk SUV:** butuh 5–10 instance dengan **body width GT** dan mask body-only. Saat ini baru 2 instance Avanza/Mobilio-class yang punya referensi body.
- **Jangan pakai offset global**; masalahnya adalah definisi/mask source, bukan bias sensor.

---

## 6. Reproduksi

```powershell
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  out\body-w-test\make_masks.py

& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  out\body-w-test\test_multi.py
```

## 7. Artefak

| Berkas | Isi |
|---|---|
| `out/body-w-test/detections.json` | 36 deteksi + bbox dari 6 frame |
| `out/body-w-test/masks/` | Mask YOLO per kendaraan |
| `out/body-w-test/crops/` | Crop kendaraan |
| `out/body-w-test/multi_results.json` | W raw/body per kendaraan |
| `scripts/body_mask_clean.py` | Cleaner median + step-clipping |
| `out/body-w-test/test_t0.py` | Uji mask GrabCut vs cleaner |
| `out/body-w-test/test_multi.py` | Uji 8 tall car |
