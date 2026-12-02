# Cawang: Apakah UrbanOmniDetect-2 Akurat untuk Mengukur L/W/H?

**Tanggal:** 1 Desember 2026  
**Pertanyaan:** kalau 8 corner UrbanOmniDetect-2 dipakai untuk mengukur kendaraan di Cawang, apakah L/W/H-nya akurat?  
**Kamera:** dash fit Cawang `f=1082,58`, pitch `2,432°`, yaw `0,271°`, `h=8,876 m`, `cx,cy=640,360`.

---

## 1. Ringkasan

1. **Tidak akurat untuk L/W/H.** Pada mobil Cawang t=0, fit bebas memberi **L 3,74 m; W 1,90 m; total H 2,22 m** — di luar kelas Avanza/BR-V/Mobilio (L 4,19–4,45; W 1,66–1,78; H 1,68–1,70).
2. **RMS lebih rendah bukan berarti benar.** Fit bebas punya RMS **2,52 px**, lebih rendah dari fit dengan dimensi diketahui (RMS **4,89–5,60 px**), tetapi caranya: mengangkat box **0,423 m** dari tanah dan memendekkan L. Itu overfit ke corner yang semantik/noisy.
3. **UrbanOmni gagal mendeteksi target 40 ft.** Pada frame `full_t86.2.png`, 20 kendaraan terdeteksi, tetapi **tidak ada satu pun** yang cocok dengan bbox truk target (`175,425,415,647`); seed IoU semua 0. Jadi tidak ada 8 corner untuk diukur.
4. **8 corner tetap berguna untuk pose/height anchor.** Laporan sebelumnya menunjukkan H-Ruler rear-face/roof-peak memberi `h=8,707 m` (**−1,9%**) dan stabil 0,24% antar dua kendaraan. Rata-rata 4 edge memberi −8,3%; front face −13,3%; bbox −34,9%.
5. **Kesimpulan:** UrbanOmni adalah **pose prior / initializer / camera-height anchor**, bukan alat ukur L/W/H. Untuk pengukuran, corner harus di-refine ke tepi, alas di bidang tanah, dan dimensi dikunci oleh known dimension atau multi-frame.

---

## 2. Uji 40 ft truck

Frame: `out/cawang-e2e/probe/full_t86.2.png`  
Seed bbox: `175,425,415,647` (truk 40 ft SINKOR)  
Model: `urbanomnidetect_v2_s_640.pt`, `imgsz=1280`, `conf=0.10`.

Hasil: 20 kendaraan terdeteksi (car/truck/bus), **0 dengan IoU ke seed**. Deteksi truk terbesar ada di bbox lain (mis. `728,55,375,93–792,63,438,12`), bukan target.

**Implikasi:** zero-shot UrbanOmni tidak bisa dipakai untuk mengukur truk 40 ft di frame ini. Model perlu detektor/fine-tune untuk truk, atau gunakan mask/box fit.

---

## 3. Uji mobil Cawang t=0

Objek: `urbanomni_probe6.json` t0 idx 0, bbox `773,77,546,62–864,84,643,83`, conf `0,873`. Model vision: MPV Honda BR-V/Mobilio/Avanza-class (keyakinan rendah–sedang).

### 3.1 Fit bebas vs dimensi diketahui

| Fit | L | W | H box | Z0 | Total H | RMS |
|---|---:|---:|---:|---:|---:|---:|
| **Bebas** (`X,Y,Z0,yaw,L,W,H`) | **3,740** | **1,901** | 1,794 | **0,423** | **2,216** | **2,52 px** |
| Known Avanza gen-2 | 4,190 | 1,660 | 1,695 | 0 | 1,695 | 5,60 px |
| Known Avanza gen-3 | 4,395 | 1,730 | 1,700 | 0 | 1,700 | 5,07 px |
| Known BR-V | 4,450 | 1,780 | 1,680 | 0 | 1,680 | 4,89 px |

Kelas sebenarnya: L **4,19–4,45 m**, W **1,66–1,78 m**, H **1,68–1,70 m**. Fit bebas keluar di ketiga sumbu.

### 3.2 Mengapa RMS bebas lebih rendah

Fit bebas memakai `Z0=0,423 m`: box tidak duduk di tanah, melainkan mengambang. Dengan `H=1,794 m`, atap box berada di **2,216 m** — 31% di atas atap mobil. L dikompresi ke 3,74 m dan W dilebarkan ke 1,90 m untuk mengejar 8 corner yang tidak konsisten dengan box vertikal.

**Bukti visual:** `out/urbanomni-test/free_vs_known.png` — box merah (bebas) mengambang dan terlalu besar; box hijau (known dims) mengikuti mobil.

---

## 4. H-Ruler dari 8 corner (laporan sebelumnya)

| Ruler | Tinggi px | `h` (m) | Error vs 8,876 |
|---|---:|---:|---:|
| Rata-rata 4 edge | 64,52 | 8,138 | −8,3% |
| **Rear face / roof peak** | **56,10 / 56,41** | **8,707** | **−1,9%** |
| Front face | 72,66 / 72,90 | 7,698 | −13,3% |
| Bbox 2D | 97,21 | 5,779 | −34,9% |

Artinya corner UrbanOmni bisa memberi **h** yang layak jika ruler-nya benar, tetapi **bukan** box yang cukup akurat untuk L/W/H.

---

## 5. Putusan

1. **Jangan pakai UrbanOmni untuk L/W/H final.** Corner 8 titik terlalu noisy/semantik; fit bebas tidak identifiabel dan bisa memberi dimensi salah dengan RMS rendah.
2. **Gunakan UrbanOmni untuk:**
   - deteksi/bbox awal,
   - pose/heading prior,
   - camera-height anchor dengan rear-face/roof-peak ruler.
3. **Kalau mau mengukur dari UrbanOmni:**
   - refine 8 corner ke tepi mask/edge,
   - paksa alas box di `Z=0`,
   - kunci satu/dua dimensi (known dimension) atau multi-frame,
   - jangan biarkan `Z0` bebas tanpa penalti.
4. **Truk:** zero-shot gagal mendeteksi target 40 ft; perlu model khusus truk atau pendekatan mask/box.

---

## 6. Reproduksi

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"
& $py out\urbanomni-test\fit_cawang_t0.py
& $py out\urbanomni-test\fit_known_dims.py
& $py out\urbanomni-test\fit_free_init_known.py
& $py out\urbanomni-test\overlay_free_vs_known.py
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  out\urbanomni-test\run_cawang_40ft.py
```

## 7. Artefak

| Berkas | Isi |
|---|---|
| `out/urbanomni-test/urbanomni_40ft.json` | 20 deteksi UrbanOmni pada frame 40 ft; target tidak ada |
| `out/urbanomni-test/free_vs_known.png` | Overlay fit bebas vs known dims |
| `out/urbanomni-test/fit_cawang_t0.py` | Fit 8 corner dengan kamera Cawang |
| `out/urbanomni-test/fit_known_dims.py` | Fit pose dengan dimensi diketahui |
| `out/urbanomni-test/fit_free_init_known.py` | Fit bebas dari inisialisasi known dims |
| `out/urbanomni-test/overlay_free_vs_known.py` | Pembuat overlay |
