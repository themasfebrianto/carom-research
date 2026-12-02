# Cawang: Seberapa Akurat Pengukuran dari Envelope?

**Tanggal:** 1 Desember 2026  
**Pertanyaan:** kalau kendaraan diukur dari envelope / mask Cawang, apakah akurat?  
**Objek uji:** kontainer 20 ft TEMA, frame `t=247`, mask container-only, ISO 6,058 × 2,438 × 2,591 m.

---

## 1. Ringkasan

1. **Envelope naif tidak akurat untuk objek yang dasarnya di atas tanah.** Container-only memberi **L 9,036 m (+49,2%)** dan **W 3,118 m (+27,9%)**. Kontainer duduk **1,772 m** di atas jalan; lower envelope bukan kontak tanah.
2. **Box fit tanpa dimensi acuan juga tidak identifiabel.** Dengan `H`, `W`, dan `yaw` bebas, banyak solusi memberi IoU hampir sama: L **+5,5% sampai +11,9%**, W **+8,3% sampai +16,0%**, H **+8,2% sampai +16,7%**.
3. **Memaku `H` saja belum cukup.** Dengan `H=2,591` dan `yaw=0`, L masih **−2,7% sampai −3,2%**; dengan `yaw` bebas, optimizer lain bisa memberi **−5,4%** atau **−0,2%** pada IoU yang hampir sama.
4. **Memaku `H` dan `W` membuat L akurat dan stabil:** **6,030–6,054 m (−0,5% sampai −0,1%)** pada tiga seed. Ini bukti geometri/kalibrasi benar, tetapi bukan pengukuran ODOL untuk W/H — karena W dan H justru diasumsikan.
5. **Kesimpulan:** akurasi tidak datang dari envelope saja, tetapi dari **constraint tambahan**. Untuk L kontainer dengan H/W standar, akurasi <0,5% bisa dicapai. Untuk mendeteksi over-width/over-height, dimensi yang diperiksa tidak boleh diasumsikan; perlu kontak tanah, multi-frame, atau view kedua.

---

## 2. Setup

| Komponen | Nilai |
|---|---|
| Kalibrasi | `f=1082,6 px`, pitch `2,432°`, `h=8,876 m`, `cx,cy=640,360` |
| Mask | `out/timepass/gsam2_20ft/container_mask_0.npy` |
| Crop | `230,450,430,680` |
| Resolusi fit | 256 × 256, IoU siluet |
| ISO 20 ft | L 6,058; W 2,438; H 2,591 m |
| Hasil mesh lama | L 6,046 (−0,2%); W 2,437 (−0,04%); IoU 0,972 |

---

## 3. Hasil

### 3.1 Envelope naif vs mesh fit

| Metode | L | W | Error L | Error W | Catatan |
|---|---:|---:|---:|---:|---|
| Lower envelope container-only | **9,036** | **3,118** | **+49,2%** | **+27,9%** | Titik bawah container 1,77 m di atas tanah |
| Mesh fit, H=2,591 | **6,046** | **2,437** | **−0,2%** | **−0,04%** | Hasil lama, satu local minimum |

### 3.2 Box fit dengan H bebas

| Seed | L | W | H | IoU | Error L / W / H |
|---:|---:|---:|---:|---:|---|
| 0 | 6,390 | 2,639 | 2,803 | 0,9733 | +5,5% / +8,3% / +8,2% |
| 1 | 6,586 | 2,827 | 3,023 | 0,9727 | +8,7% / +16,0% / +16,7% |
| 2 | 6,780 | 2,783 | 2,953 | 0,9725 | +11,9% / +14,1% / +14,0% |

Semua solusi punya IoU ~0,973. **Tidak ada satu jawaban.**

### 3.3 H dipaku, yaw bebas

| Run | L | W | H | IoU | Error L |
|---|---:|---:|---:|---:|---:|
| Existing `container_fit.json` | 6,046 | 2,437 | 2,591 | 0,9719 | −0,2% |
| Seed 0, optimizer lain | 5,731 | 2,421 | 2,591 | 0,9721 | **−5,4%** |

Perbedaan 0,3 m dengan IoU yang praktis sama. **Hasil 0,2% bukan bukti kekokohan.**

### 3.4 H dipaku, yaw=0

| Seed | L | W | IoU | Error L / W |
|---:|---:|---:|---:|---|
| 0 | 5,872 | 2,470 | 0,9733 | −3,1% / +1,3% |
| 1 | 5,892 | 2,496 | 0,9732 | −2,7% / +2,4% |
| 2 | 5,862 | 2,495 | 0,9732 | −3,2% / +2,3% |

Yaw yang diketahui mengurangi sebaran, tetapi L tetap bias ~3%.

### 3.5 H dan W dipaku, yaw=0

| Seed | L | Z0 | IoU | Error L |
|---:|---:|---:|---:|---:|
| 0 | 6,041 | 1,789 | 0,9725 | **−0,3%** |
| 1 | 6,030 | 1,779 | 0,9720 | **−0,5%** |
| 2 | 6,054 | 1,788 | 0,9725 | **−0,1%** |

Stabil di tiga seed. Ini batas atas akurasi single-frame bila penampang melintang diketahui.

---

## 4. Interpretasi

- **Envelope naif** hanya benar bila titik ekstremnya benar-benar di tanah. Whole truck side-view masih bisa memberi L ~1,3%; container-only yang elevated memberi +49%.
- **Siluet tunggal tidak menentukan skala.** Box fit dengan H/W bebas punya banyak minimum lokal dengan IoU hampir sama. Ini bukan soal optimizer; ini degenerasi.
- **Satu dimensi acuan (H) belum cukup** untuk L/W. Dua dimensi acuan (H+W) baru mengunci L.
- **Untuk ODOL, dimensi yang diperiksa tidak boleh diasumsikan.** Kalau W dipaku 2,438 m, sistem tidak mungkin mendeteksi container over-width. Jadi H+W fixed berguna untuk **validasi geometri dan L kontainer**, bukan untuk mendeteksi pelanggaran W/H.
- **Avanza** lebih sulit: H stabil (1,695–1,700 m), tetapi L/W berubah 4–5% antar generasi. Memaku H saja tidak cukup; perlu multi-frame atau dimensi acuan lain. H-Ruler Avanza-class yang −8,8% menunjukkan bias kontak tanah.

---

## 5. Implikasi

| Tujuan | Metode | Status |
|---|---|---|
| L kontainer, tipe & cross-section diketahui | Fit dengan H+W ISO dipaku | **Akurat <0,5%** |
| L truk whole-body, side view | Lower envelope + kontak tanah | **~1,3%** (referensi asumsi) |
| W/H truk/container | Envelope / box fit bebas | **Belum layak**; ambigu |
| W/H mobil/Avanza | Envelope / box fit bebas | **Belum layak**; ground-contact bias |
| ODOL W/H | Perlu multi-frame, kontak tanah, atau view kedua | **Belum terbukti** |

---

## 6. Reproduksi

```powershell
$py = "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe"

# envelope naif pada container-only
& $py out\envelope-run\envelope_container_test.py

# box fit H bebas
& $py out\envelope-run\container_freeh_test.py

# H dipaku, yaw 0
& $py out\envelope-run\container_yaw_test.py

# H+W dipaku, yaw 0
& $py out\envelope-run\container_known_w_test.py

# whole-truck envelope
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  scripts\cawang_measure_frame.py `
  --image out\cawang-e2e\probe\full_t86.2.png `
  --seed-bbox 175,425,415,647 `
  --out out\envelope-run\40ft.png `
  --json out\envelope-run\40ft.json
```

---

## 7. Artefak

| Berkas | Isi |
|---|---|
| `out/envelope-run/container_envelope_vs_mesh.png` | Overlay envelope +49% vs mesh 0,2% |
| `out/envelope-run/container_freeh_results.json` | Tiga solusi H bebas |
| `out/envelope-run/container_yaw_results.json` | H fixed/yaw fixed dan H free/yaw fixed |
| `out/envelope-run/40ft.json`, `20ft.json` | Run whole-truck envelope |
| `out/envelope-run/envelope_container_test.py` | Uji envelope naif |
| `out/envelope-run/container_freeh_test.py` | Uji H bebas |
| `out/envelope-run/container_yaw_test.py` | Uji yaw tetap |
| `out/envelope-run/container_known_w_test.py` | Uji H+W tetap |
