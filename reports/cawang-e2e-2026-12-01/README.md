# Cawang End-to-End: Box + Homografi (Single-Frame Core)

**Tanggal:** 1 Desember 2026  
**Tujuan:** membuat jalur pengukuran Cawang yang benar-benar jalan: kalibrasi dash fit → deteksi/segmentasi → box 3D → ukur L/W/H → BEV, dengan angka yang bisa diaudit dan tidak mustahil.

Fokus hanya **Cawang**. Situs lain tidak dipakai.

---

## 1. Ringkasan

- **Kalibrasi Cawang sudah benar.** Kontainer 20 ft TEMA: L **6,046 m** vs 6,058 m (**−0,2%**), W **2,437 m** vs 2,438 m (**−0,04%**), IoU 0,972.
- **Panjang truk side-view sekarang bekerja.** 40 ft SINKOR: L **14,795 m** vs total referensi ±14,6 m (**+1,3%**). Ini dari **lower envelope** + back-projection H, bukan tangent-hull length.
- **Tangent hull bukan lagi sumber panjang.** Pada kontainer 20 ft, tangent hull memberi L 7,871 m (+29,9%), W 2,873 (+17,8%), H 3,351 (+29,3%). Mesh fitting pada objek yang sama memberi −0,2% / −0,04%.
- **BEV sudah benar:** near di bawah, far di atas; kamera di bawah-tengah; footprint truk 40 ft berada di lajur kiri pada 30–40 m.
- **Rear view tidak dipaksa.** SUV rear: panjang tidak diukur (lower envelope hanya memberi lebar), W 2,04 m (+10% vs ±1,85 m), H 1,84 m. Status `valid=no`, bukan angka palsu.
- **Belum selesai:** lebar/tinggi truk side-view belum terukur penuh (W prior, H tangent hull), dan layer video/tracking masih perlu dirapikan. Avanza/multi-frame belum.

---

## 2. Yang diperbaiki dari pipeline sebelumnya

Pipeline `scripts/cawang_realtime_box.py` memakai tangent hull untuk **semua** kendaraan. Akibatnya muncul angka mustahil:

- `#1 car L 1.6 W 2.0 H 1.5`
- `#4 car L 2.0 W 2.1 H 1.7`
- `#7 bus L 1.4 W 2.1 H 2.3`
- `#35 car L 2.1 W 2.1 H 2.0`

Pipeline baru (`scripts/cawang_measure.py` / `cawang_measure_frame.py`):

1. **Panjang** dari lower envelope + dua ujung kontak tanah, di-back-project lewat `H`.
2. **View gate**: panjang hanya dipakai untuk side/3/4 view; rear view ditolak.
3. **Lebar/tinggi** dari tangent hull hanya jika `hull_iou` cukup; jika tidak, prior kelas dengan flag.
4. **Gate kelas**: car 3,0–5,6 m; truck 4,0–20 m; bus 6–15 m. Angka di luar range dibuang.
5. **BEV** diperbaiki: sumbu Y dibalik, kamera di bawah-tengah.
6. **CSV/JSON** memuat sumber tiap dimensi (`lower_envelope`, `tangent_hull`, `prior`) dan `valid`/`fully_measured`.

---

## 3. Hasil

| Objek | View | L (m) | L referensi | Error L | W (m) | W referensi | Error W | H (m) | Sumber L / W / H | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| **20 ft TEMA container-only** | side | **6,046** | 6,058 | **−0,2%** | **2,437** | 2,438 | **−0,04%** | 2,591 (fixed) | mesh / mesh / fixed | **lulus** |
| **40 ft SINKOR whole truck** | side | **14,795** | 14,600* | **+1,3%** | 2,400 | 2,438** | −1,6% | 4,280 | lower_env / prior / tangent | **L lulus** |
| 20 ft TEMA whole truck | side | 11,133 | — | — | 2,400 | — | — | 4,280 | lower_env / prior / tangent | tidak ada GT total |
| 40 ft SINKOR container-only | side | 12,450 | 12,192 | +2,1% | 2,100 | 2,438 | −13,9% | 2,591 (fixed) | mesh / mesh / fixed | W tidak layak |
| SUV rear | rear | — | — | — | 2,041 | 1,850 | +10,3% | 1,835 | none / lower_env / tangent | **L ditolak** |

\* Total referensi 14,6 m = kontainer 40 ft 12,192 m + kabin/sasis ±2,4 m. Ini asumsi, bukan GT terukur.  
\** W referensi adalah lebar kontainer 2,438 m, bukan lebar total truk. W 2,40 m berasal dari prior kelas, bukan pengukuran.

**Bukti visual:** `frame_40ft.png`, `frame_20ft.png`, `frame_suv.png`; panel BEV gabungan: `bev_check.png`.

---

## 4. Kenapa 40 ft SINKOR bisa, SUV tidak

- **40 ft SINKOR**: dilihat dari samping. Lower envelope menyapu seluruh sisi truk; dua ujungnya adalah kontak tanah depan dan belakang. Back-projection memberi 14,795 m.
- **SUV rear**: dilihat dari belakang. Lower envelope hanya menyapu lebar belakang. Dua ujung sepanjang arah jalan bukan panjang kendaraan, melainkan lebar yang terproyeksi miring. Pipeline menolak memberi panjang — ini perilaku yang benar.
- **Tangent hull side-view** mencoba menebak pivot/sisi, tetapi pada 3/4 view sisi samping ikut terhitung. Karena itu tangent hull bukan sumber panjang.

---

## 5. Batas yang masih ada

1. **Lebar truk side-view belum terukur penuh.** `W_env` 2,82 m (40 ft) dan 2,90 m (20 ft) terlalu lebar karena bottom band masih menangkap sisi/mirror. Nilai 2,40 m adalah prior, bukan hasil ukur.
2. **Tinggi truk side-view belum tervalidasi.** H 4,28 m dari tangent hull; kontainer 20 ft mesh fit memakai H fixed 2,591 m. Jangan klaim H truk sampai ada mesh/template.
3. **Video/tracking belum rapi.** Fokus bisa berpindah track; CSV per track masih terfragmentasi. Untuk bukti, gunakan `cawang_measure_frame.py` per frame.
4. **Avanza/multi-frame belum.** Rear view tidak bisa panjang; perlu side/front view atau multi-frame dengan perubahan aspek.
5. **Satu frame, satu siang.** Belum diuji malam/hujan/oklusi berat.

---

## 6. Definisi selesai — status

| Target | Status |
|---|---|
| 20 ft container ≤2% | **lulus** (0,2%) |
| 40 ft truck total ≤5% | **lulus** (1,3% vs asumsi 14,6 m) |
| Avanza ≤5% | belum (rear view; perlu view lain/multi-frame) |
| BEV benar (near bawah, far atas) | **lulus** |
| Tidak ada angka mustahil | **lulus** di single-frame; video perlu gate yang sama |
| Video end-to-end stabil | belum (tracking/focus) |

**Kesimpulan:** core pengukuran single-frame Cawang sudah jalan dan auditable. Yang tersisa adalah lebar/tinggi truk, layer video/tracking, dan benchmark Avanza/multi-frame.

---

## 7. Berkas

| Berkas | Isi |
|---|---|
| `measurements.csv` | Tabel lengkap hasil dan sumber tiap dimensi |
| `frame_40ft.png/.json` | Overlay 40 ft SINKOR, L=14,795 m |
| `frame_20ft.png/.json` | Overlay 20 ft TEMA whole truck, L=11,133 m |
| `frame_suv.png/.json` | Overlay SUV rear; L ditolak, W/H saja |
| `bev_check.png` | Tiga panel BEV; cek orientasi dan footprint |
| `20ft_container_mesh_fit.json` | Mesh fit container-only: 6,046 × 2,437 × 2,591, IoU 0,972 |
| `40ft_container_mesh_fit.json` | Mesh fit container-only 40 ft: L 12,45, W 2,10, IoU 0,792 |

Skrip:

- `scripts/cawang_measure_frame.py` — single-frame measurement + overlay + JSON (dipakai untuk bukti di laporan ini).
- `scripts/cawang_measure.py` — versi video; masih perlu perbaikan tracking/focus.
- `scripts/cawang_realtime_box.py` — pipeline lama (tangent hull); jangan dipakai untuk angka.

Perintah 40 ft:

```powershell
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\cawang_measure_frame.py `
  --image out\cawang-e2e\probe\full_t86.2.png `
  --seed-bbox 175,425,415,647 `
  --out out\cawang-e2e\frame_40ft.png `
  --json out\cawang-e2e\frame_40ft.json
```

---

## 8. Langkah berikutnya

1. **Lebar/tinggi truk:** gunakan mesh fitting container-only (20 ft sudah 0,2%) atau multi-frame template; jangan pakai `W_env` side-view.
2. **Avanza:** cari frame side/front yang jelas, lalu ukur L/W/H dengan mesh/footprint; bandingkan 4,4 × 1,7 × 1,7 m.
3. **Multi-frame:** track 10–30 frame, aspect change ≥10–20°, optimasi L/W/H dengan kontak tanah + prior kelas.
4. **Video:** perbaiki focus/track; output hanya track yang `valid`, dengan box per frame (bukan median track yang bercampur).
5. **Baru generalisasi** ke kamera lain setelah Cawang single-frame + video stabil.
