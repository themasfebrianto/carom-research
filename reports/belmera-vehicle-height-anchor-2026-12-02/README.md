# BELMERA: dash + garis solid + tinggi kendaraan — hasil negatif (kendaraan 3/4)

**Tanggal:** 2 Desember 2026  
**Tujuan:** menguji apakah combo dash + garis solid + tinggi kendaraan yang sudah tervalidasi bisa memilih `W` di BELMERA, seperti yang berhasil di Cawang.  
**Data:** frame BELMERA `out/vehicle_id/belmera_frames/t30.png` (1280x720); kendaraan `mask_0_car_0.86` (bbox 405,523–519,640); Toyota Fortuner (W body 1,855 m; H 1,835 m; L 4,795 m).

---

## 1. Ringkasan

1. **Uji BELMERA gagal dengan kendaraan ini.** Box 3D dengan H fixed menghasilkan lebar body 1,50–1,53 m (error −17% s/d −19%) dan panjang 4,49–5,54 m; tidak ada optimum interior yang memilih `W`.
2. **IoU justru naik monoton terhadap W:** 3,0 → 0,8410; 3,3 → 0,8849; 3,6 → 0,9153; 3,9 → 0,9315. Ini pola degenerasi yang sama seperti anchor Higer bus: box yang lebih jauh/lebih panjang lebih cocok dengan mask.
3. **Penyebab utama: kendaraan BELMERA tampak 3/4 belakang, bukan face/rear.** Lebar dan panjang tidak terpisah dari satu siluet 3/4; box menukar W dan L. Tinggi saja tidak cukup untuk mengunci skala.
4. **Kesimpulan:** BELMERA membutuhkan kendaraan **face/rear** atau annotasi manual 5 titik. Jangan memakai kendaraan 3/4 sebagai anchor lebar. Hasil Cawang tetap valid karena kendaraannya face/rear.

---

## 2. Metode

- Kamera tiap kandidat W diambil dari solid-line fit yang sudah ada:
  - `videos/frames/belmera_solid_w3.0.json` → f=985,3; h=8,80; pitch=12,91°
  - `videos/frames/belmera_solid_w3.3.json` → f=890,8; h=9,63; pitch=14,23°
  - `videos/frames/belmera_solid_w3.6.json` → f=811,6; h=10,44; pitch=15,55°
  - `videos/frames/belmera_solid_w3.9.json` → f=744,1; h=11,23; pitch=16,88°
- `scripts/vehicle_height_anchor_belmera.py` memakai metode 3D box ke mask yang sama dengan `fit_suv.py`: H kendaraan dipaku, `X/Y/yaw/L/W` bebas, objektif IoU siluet.
- Kendaraan: Toyota Fortuner; lebar/panjang pabrik dibandingkan dengan hasil fit.

---

## 3. Hasil

| W (m) | f (px) | carW fit | error W | carL fit | error L | IoU | mean abs error W/L |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 3,0 | 985,3 | 1,533 | −17,37% | 5,536 | +15,45% | 0,8410 | 16,41% |
| 3,3 | 890,8 | 1,501 | −19,06% | 5,383 | +12,26% | 0,8849 | 15,66% |
| 3,6 | 811,6 | 1,501 | −19,10% | 5,406 | +12,75% | 0,9153 | 15,93% |
| 3,9 | 744,1 | 1,525 | −17,79% | 4,493 | −6,31% | 0,9315 | 12,05% |

Best by mean dimensi: W=3,9 (12,05%), tetapi error W masih −17,8%; IoU naik monoton. Tidak ada pilihan W yang benar-benar konsisten.

---

## 4. Interpretasi

- **Bukan karena H salah.** Tinggi Fortuner 1,835 m sudah dipakai; box fit memakai metode yang sama dengan Cawang.
- **Bukan karena solid line tidak membantu.** Solid line sudah memutus degenerasi dash-only; tetapi kendaraan 3/4 membuat W dan L tidak terpisah.
- **Tinggi saja tidak cukup.** Untuk memilih W, dibutuhkan lebar body yang terukur face/rear; kalau tidak, box bebas akan menukar W/L dan IoU naik monoton.
- **Gate pandangan wajib.** Riset `view_gate` sudah menunjukkan 15/23 kendaraan 3/4 tidak measurable untuk lebar; BELMERA adalah contoh nyata.

---

## 5. Langkah berikutnya

1. Cari kendaraan **face/rear** di BELMERA (frame lain) atau pakai sepeda motor/mobil yang benar-benar menghadap kamera.
2. Kalau tidak ada, annotasi manual 5 titik (body-L/R, lane-L/R, contact) pada 3–5 kendaraan; ini yang dipakai `svld-anchor-higer` untuk memutus degenerasi.
3. Uji ulang dengan joint fit dash+solid+box; jangan andalkan satu box 3/4.
4. Untuk produksi: gate face/rear + 3–5 kendaraan; kalau gagal, fallback ke kontainer/ukur W sekali per site.
5. Cawang tetap bukti positif: 4 face/rear, W=3,6 dipilih (lihat `reports/vehicle-height-anchor-2026-12-02/`).

---

## 6. Berkas

| Berkas | Isi |
|---|---|
| `scripts/vehicle_height_anchor_belmera.py` | Uji box kendaraan BELMERA per W |
| `out/vehicle_height_anchor/belmera_vehicle_height_anchor.csv/.json` | Hasil per W |
| `videos/frames/belmera_solid_w3.0/3.3/3.6/3.9.json` | Kamera solid-fit per W |
| `out/vehicle_id/belmera_frames/t30.png` | Frame BELMERA |
| `out/vehicle_id/yolo/mask_0_car_0.86.png` | Mask Fortuner |
