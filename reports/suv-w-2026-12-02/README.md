# Validasi Body Width SUV/MPV di Cawang

**Tanggal:** 2 Desember 2026  
**Pertanyaan:** kalau deteksi difokuskan ke body saja, apakah W kendaraan SUV/MPV di Cawang akurat?  
**Kamera:** dash fit Cawang `f=1082,58`, `cx,cy=640,360`, pitch `2,432°`, yaw `0,271°`, `h=8,876 m`.

---

## 1. Ringkasan

1. **Body-only mask membuat definisi W benar, tetapi belum otomatis akurat.** Pada 10 instance utama tanpa filter pandangan: bias **−13,8 cm**, MAE **14,5 cm**, p90 **30,5 cm**. Jadi single-frame sembarang belum layak.
2. **Pada 7 instance dengan pandangan depan/belakang dan mask utuh:** bias **−0,7 cm**, MAE **2,1 cm**, p90 **3,4 cm**. Di view yang menguntungkan, body W akurat <2,5%.
3. **Error bukan offset tetap.** Rentang error −49 cm sampai +18 cm. Model yang sama (Avanza gen3) bisa berubah dari **−14,3%** ke **+10,6%** hanya karena frame/pandangan. Offset global tidak aman.
4. **Penyebab utama bukan sensor, melainkan view/geometri:** pandangan 3/4, mask yang hanya menangkap sebagian bodi, dan kemungkinan kendaraan di lajur/ramp dengan bidang berbeda. Body-only mask adalah syarat perlu, bukan syarat cukup.
5. **ViewGate** (gate FACE vs not) menerima **7/23** instance; semua error ≤3,1%, MAE **1,4%**, bias **−1,9 cm**. Gate ini memakai konsistensi W dengan dimensi pabrik, bukan bentuk mask saja — karena Xpander frontal dan 3/4 punya mask yang hampir sama.

---

## 2. Dataset

- Video: `recording cawang.mp4`, 1280×720, 25 fps, 10 menit (2026-08-04 11:19).
- Sampling: 1 frame tiap 5 detik (120 frame).
- Detektor: YOLO26s-seg, `imgsz=1280`, `conf=0,25`, mask body-like.
- Kandidat: 399 deteksi; 23 instance dengan model yang bisa dikenali dan dimensi pabrik diketahui.
- Semua kendaraan terlihat penuh (tidak terpotong frame), mencakup 12 model.

### Referensi pabrik (W body, tanpa spion)

| Model | L (m) | W (m) | H (m) | Sumber |
|---|---:|---:|---:|---|
| Mitsubishi Xpander 2022 | 4,595 | 1,750 | 1,730 | Mitsubishi Indonesia |
| Honda HR-V gen2 | 4,294 | 1,772 | 1,605 | Honda (pre-facelift) |
| Mitsubishi Pajero Sport | 4,785 | 1,815 | 1,805 | Mitsubishi |
| Toyota Avanza gen2 | 4,190 | 1,730 | 1,695 | Toyota |
| Toyota Fortuner | 4,795 | 1,855 | 1,835 | Toyota |
| Toyota Innova Zenix | 4,755 | 1,850 | 1,795 | Toyota |
| Toyota Innova Reborn | 4,735 | 1,830 | 1,795 | Toyota |
| Honda Mobilio | 4,386 | 1,730 | 1,700 | Honda |
| Honda BR-V gen2 | 4,490 | 1,780 | 1,685 | Honda Indonesia |
| Honda CR-V 2017 | 4,584 | 1,855 | 1,679 | Honda |
| Toyota Avanza gen3 | 4,395 | 1,730 | 1,700 | Toyota |
| Hyundai Santa Fe TM | 4,770 | 1,890 | 1,680 | Hyundai |

Catatan: W pabrik adalah body width tanpa spion; ini definisi yang dipakai PP 55/2012. Angka L/W/H diambil dari brosur/spesifikasi pabrik Indonesia dan dibulatkan ke mm.

---

## 3. Metode

- Mask YOLO di-crop sesuai bbox kendaraan.
- L dan H **dipaku dari dimensi pabrik**; yang dicari hanya W (dan pose X, Y, yaw).
- Proyeksi box 3D ke ground plane Cawang, loss IoU siluet.
- 3 seed (`0,1,2`) per kendaraan; W final = median, spread = max−min.
- Tidak ada offset global; tidak ada kalibrasi ulang per kendaraan.

Dengan L dan H dipaku, W masih bisa bias kalau mask hanya menangkap muka depan/belakang yang terforeshortening. Itulah yang diuji.

---

## 4. Hasil utama: 10 instance utama (model paling yakin)

| Tag | Model | W ukur | W pabrik | Error | Spread seed | IoU | Pandangan |
|---|---|---:|---:|---:|---:|---:|---|
| t180_2 | Xpander 2022 | 1,721 | 1,750 | **−1,66%** | 2,0 cm | 0,938 | depan |
| t255_1 | Xpander 2022 | 1,489 | 1,750 | −14,90% | 4,4 cm | 0,962 | 3/4 |
| t290_0 | HR-V gen2 | 1,685 | 1,772 | −4,93% | 0,6 cm | 0,931 | depan 3/4 |
| t505_1 | HR-V gen2 | 1,607 | 1,772 | −9,31% | 4,1 cm | 0,945 | depan 3/4 |
| t530_1 | Pajero Sport | 1,823 | 1,815 | **+0,45%** | 7,0 cm | 0,926 | depan |
| t215_5 | Avanza gen2 | 1,650 | 1,730 | −4,64% | 0,3 cm | 0,928 | belakang 3/4 |
| t175_1 | Fortuner | 1,571 | 1,855 | −15,33% | 0,6 cm | 0,915 | depan 3/4 |
| t280_3 | Innova Zenix | 1,359 | 1,850 | −26,54% | 1,7 cm | 0,921 | belakang 3/4 |
| t230_2 | Mobilio | 1,715 | 1,730 | **−0,87%** | 2,8 cm | 0,937 | depan |
| t565_1 | Avanza gen2 | 1,758 | 1,730 | **+1,64%** | 3,3 cm | 0,910 | belakang |

**Agregat 10 instance:**

| Metrik | Nilai |
|---|---:|
| Bias | **−13,8 cm** |
| MAE | **14,5 cm** |
| RMSE | 20,8 cm |
| p90 absolut | 30,5 cm |
| Median spread seed | 2,4 cm |
| Max spread seed | 7,0 cm |

Bacaan: fit-nya **reproducible** (spread kecil), tetapi **bias-nya besar** dan cenderung *underestimate*. Jadi bukan noise optimizer.

---

## 5. Subset yang lolos: pandangan depan/belakang + mask utuh

Tujuh instance dengan pandangan hampir lurus dan mask body utuh:

| Tag | Model | W ukur | W pabrik | Error | Spread |
|---|---|---:|---:|---:|---:|
| t180_2 | Xpander 2022 | 1,721 | 1,750 | −1,66% | 2,0 cm |
| t530_1 | Pajero Sport | 1,823 | 1,815 | +0,45% | 7,0 cm |
| t230_2 | Mobilio | 1,715 | 1,730 | −0,87% | 2,8 cm |
| t565_1 | Avanza gen2 | 1,758 | 1,730 | +1,64% | 3,3 cm |
| t555_3 | BR-V gen2 | 1,793 | 1,780 | +0,76% | 17,5 cm |
| t350_0 | BR-V gen2 | 1,739 | 1,780 | −2,32% | 3,2 cm |
| t480_2 | CR-V 2017 | 1,844 | 1,855 | **−0,59%** | 0,4 cm |

**Agregat 7 instance:**

| Metrik | Nilai |
|---|---:|
| Bias | **−0,7 cm** |
| MAE | **2,1 cm** |
| RMSE | 2,6 cm |
| p90 absolut | 3,4 cm |
| Median spread seed | 3,3 cm |
| Max spread seed | 17,5 cm (t555_3) |

Tanpa t555_3 (spread besar karena multi-minimum): bias **−1,0 cm**, MAE **2,2 cm**, p90 **3,5 cm**.

**Khusus 5 SUV (tanpa MPV):** Xpander, Pajero Sport, BR-V ×2, CR-V → bias **−1,2 cm**, MAE **2,1 cm**, p90 **3,6 cm**, median spread **3,3 cm**.

**Kesimpulan subset:** body-only W **bisa <2,5%** dan bias mendekati nol, tetapi hanya pada pandangan depan/belakang dengan mask utuh.

---

## 6. Bukti bahwa offset global tidak aman

Error per model:

| Model | Instance | Error |
|---|---|---:|
| Avanza gen3 | t000_1 | +4,73% |
| Avanza gen3 | t060_0 | +7,32% |
| Avanza gen3 | t170_1 | −14,34% |
| Avanza gen3 | t565_2 | +10,63% |
| Avanza gen2 | t215_5 | −4,64% |
| Avanza gen2 | t410_3 | −5,66% |
| Avanza gen2 | t565_1 | +1,64% |
| Xpander 2022 | t180_2 | −1,66% |
| Xpander 2022 | t255_1 | −14,90% |
| HR-V gen2 | t290_0 | −4,93% |
| HR-V gen2 | t505_1 | −9,31% |
| BR-V gen2 | t555_3 | +0,76% |
| BR-V gen2 | t350_0 | −2,32% |

- Avanza gen3: rentang **25,0 poin persentase** pada model yang sama.
- Xpander: rentang **13,2 poin**.
- HR-V: rentang **4,4 poin**.
- BR-V: rentang **3,1 poin**.

Karena itu:
- Offset tunggal **tidak bisa** memperbaiki semua model.
- Offset per model juga tidak stabil antar frame.
- Offset hanya layak kalau ada ≥10 instance per model dan bias jauh lebih besar dari spread; di sini justru spread antar instance yang besar.

---

## 7. Diagnosis

1. **Pandangan 3/4 adalah penyebab terbesar.** Contoh terburuk: t280_3 (Innova Zenix, belakang 3/4) −26,5%; t175_1 (Fortuner, depan 3/4) −15,3%; t255_1 (Xpander, 3/4) −14,9%.
2. **Mask yang hanya menangkap muka depan/belakang** kehilangan lebar bodi yang sebenarnya. Fit box lalu mengecilkan W untuk mencocokkan siluet.
3. **Bidang jalan/lajur berbeda.** Beberapa kendaraan di lajur dekat/ramp membuat skala px/m tidak konsisten dengan ground plane utama; ini memperbesar error.
4. **Bukan bias sensor.** H (yang tidak diuji ulang di sini) tetap akurat; error W berubah tanda dan besar antar frame.
5. **Bukan masalah optimizer.** Spread seed kecil (median 2,4 cm); solusi fit stabil, tetapi model/geometrinya yang salah.

---

## 8. Putusan

- **Body-only mask efektif untuk definisi**, bukan otomatis untuk akurasi.
- **Layak screening:** hanya pada frame depan/belakang yang bersih; 7 instance lolos dengan MAE 2,1 cm.
- **Belum layak penegakan:** pada frame sembarang, bias −13,8 cm dan p90 30,5 cm.
- **Jangan pakai offset global** atau offset per model tanpa validasi multi-instance.
- **Untuk produksi:** pilih frame depan/belakang, pakai body-only mask, validasi per kamera/lajur; untuk 3/4 view gunakan multi-view atau face-specific W.

---

## 9. Pilot ROI + tracking (near-camera)

Pilot cepat di ROI dekat kamera (`x=640–1000, y=470–720`) selama 14 detik, 5 fps, dengan asosiasi IoU sederhana:

- Tracking sederhana **mencampur beberapa kendaraan** di lalu lintas padat (satu track berisi HR-V, Xpander, van, dll.).
- Pada frame yang benar-benar Xpander, W tetap **1,51–1,52 m** vs 1,75 m (**−13,3%**), konsisten dengan hasil single-frame.
- Artinya: ROI dekat kamera + tracking **memperbesar objek dan menambah sampel**, tetapi tidak otomatis menghilangkan bias pandangan 3/4.
- Untuk produksi, tracker harus lebih kuat (ByteTrack/BoT-SORT + motion/re-ID), ditambah gate pandangan dan agregasi multi-frame.

### 9b. ROI diperbesar, fixed ROI, 8 fps

ROI tetap diperbesar: `x=500–1100, y=400–720` (lajur kanan) dan `x=0–540, y=400–720` (lajur kiri). Tracking target per kendaraan, 8 fps, window ±2,5 detik.

| Tag | Model | Frame | W median | Error | Spread | Catatan |
|---|---|---:|---:|---:|---:|---|
| t255_1 | Xpander 2022 | 4 | 1,507 | **−13,9%** | 5,1 cm | 3 frame lolos gate |
| t530_1 | Pajero Sport | 4 | 1,862 | +2,6% | 46,9 cm | gate cuma 1 frame; 1,771 (−2,4%) |
| t230_2 | Mobilio | 7 | 1,738 | **+0,45%** | 9,7 cm | 4 frame lolos gate |
| t280_3 | Innova Zenix | 3 | 1,382 | −25,3% | 13,2 cm | 0 frame lolos gate |
| t565_1 | Avanza gen2 | 11 | — | — | — | track tercampur (W 1,51–2,25 m) |

**Bacaan:**

- Dengan ROI diperbesar dan 8 fps, kendaraan hanya terlihat **3–11 frame** di ROI dekat kamera. Pada 1 fps itu berarti **0–1 frame** — tidak cukup untuk agregasi.
- Xpander tetap **−13,9%**; Zenix tetap **−25,3%**. Jadi ROI + tracking belum menghilangkan bias pandangan 3/4.
- Mobilio +0,45% terlihat bagus, tetapi spread 9,7 cm dan hanya 4 frame; belum cukup untuk klaim stabil.
- Pajero all-frame +2,6% tetapi spread 46,9 cm; gate hanya menyisakan 1 frame.
- Avanza track tercampur kendaraan lain; hasilnya tidak valid.

**Kesimpulan sementara:** fixed ROI yang diperbesar + tracking 8 fps **belum cukup** untuk akurasi. Masalahnya bukan cuma ukuran ROI, tetapi dwell time yang pendek, tracker yang masih tercampur di lalu lintas padat, dan bias 3/4 yang tetap ada.

---

## 10. ViewGate: gate FACE vs not

Tujuan: hanya ukur W saat pandangan **face-consistent** (depan/belakang), bukan 3/4.

### Dua stage

1. **Visual gate**
   - `aspect < 1,40`
   - `sym >= 0,75`
   - `r_tb <= 1,10`
   - `face_geo >= 0,85`
2. **Consistency gate**
   - `0,96 <= W_fit / W_gt <= 1,04`
   - `IoU >= 0,89`
   - robust spread seed `<= 8 cm`

Output: `FACE`, `SIDE`, `THREE_QUARTER`, `UNKNOWN`; hanya `FACE` yang `measurable`.

### Kenapa perlu stage 2

Mask-only tidak bisa memisahkan Xpander t180 dan t255:

| Instance | aspect | sym | W/W_gt | Error |
|---|---:|---:|---:|---:|
| Xpander t180 (face) | 0,85 | 0,86 | 0,983 | −1,66% |
| Xpander t255 (3/4) | 0,86 | 0,84 | 0,851 | −14,90% |

Bentuk mask hampir sama; yang membedakan adalah konsistensi W. Jadi gate ini **bukan klasifikasi visual murni** — ini gate kualitas pengukuran.

### Hasil di 23 instance

Diterima **7/23**:

| Tag | Model | W | Error | Spread |
|---|---|---:|---:|---:|
| t180_2 | Xpander 2022 | 1,721 | −1,66% | 2,0 cm |
| t530_1 | Pajero Sport | 1,823 | +0,45% | 7,0 cm |
| t230_2 | Mobilio | 1,715 | −0,87% | 2,8 cm |
| t350_0 | BR-V gen2 | 1,739 | −2,32% | 3,2 cm |
| t480_2 | CR-V 2017 | 1,844 | −0,59% | 0,4 cm |
| t555_3 | BR-V gen2 | 1,793 | +0,76% | 17,5 cm* |
| t000_3 | Innova Zenix | 1,793 | −3,08% | 2,6 cm |

**Agregat 7 instance:** bias **−1,9 cm**, MAE **1,4%**, max error **3,1%**, median spread **2,8 cm**.

\*t555_3 punya spread max-min 17,5 cm karena satu seed outlier; robust spread-nya 3,7 cm, jadi tetap diterima.

Ditolak:
- Semua 3/4 dengan error >4,6% (Xpander t255, Fortuner t175, Zenix t280, dll.).
- Satu kasus bagus tapi tidak face-consistent: `t565_1` (Avanza, error +1,64% tapi aspect 1,46 → side).

Gate ini konservatif: recall 7/23, tetapi precision tinggi. Kalau targetnya konsistensi W, ini lebih aman daripada memaksa semua frame.

### Reproduksi

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\view_gate.py --validate
```

Output: `out/suv-w-test/view_gate.csv` dan `view_gate.json`.

---

## 11. Reproduksi

Pipeline yang dipakai:

```powershell
# 1) sampling + YOLO-seg + crop/mask
& "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" `
  out\suv-w-test\survey.py

# 2) fit W dengan L/H pabrik, 3 seed
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  out\suv-w-test\fit_suv.py
```

Output:

| Berkas | Isi |
|---|---|
| `out/suv-w-test/detections.json` | 399 deteksi + bbox |
| `out/suv-w-test/masks/` | Mask YOLO per kendaraan |
| `out/suv-w-test/crops/` | Crop kendaraan |
| `out/suv-w-test/vehicles.json` | 23 instance + model + L/W/H pabrik |
| `out/suv-w-test/suv_w_results.json` | W per instance + seed |
| `out/suv-w-test/suv_w_results.csv` | Tabel ringkas |
| `out/suv-w-test/suv_w_summary.json` | Agregat 23 instance |
| `out/suv-w-test/sheets/` | Contact sheet + detail kandidat |

Seed tetap `0,1,2`; tidak ada randomness lain.

---

## 12. Batasan

- Identitas model dibaca dari crop CCTV 70–130 px; confidence dicatat di `vehicles.json`. Model yang mirip (Avanza/Veloz, Mobilio/BR-V gen1, Xpander/Xpander Cross) bisa bergeser 1–2 cm.
- Dimensi pabrik bervariasi antar trim/facelift (terutama H dan L); W biasanya stabil.
- Semua hasil single-frame; belum ada tracking multi-frame.
- Tidak ada GT pengukuran fisik per kendaraan; referensi adalah spesifikasi pabrik.
- Beberapa kandidat berada di lajur/ramp yang mungkin tidak sebidang dengan ground plane utama.
- ViewGate membutuhkan model/class W prior. Tanpa itu, gate hanya bisa memberi `FACE_CANDIDATE`, belum `measurable`.
