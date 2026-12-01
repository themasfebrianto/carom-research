# Anchor Kendaraan Biasa: Screening Kamera dan Metode Tinggi (H-Ruler)

**Tanggal:** 30 November 2026  
**Pertanyaan:** bagaimana memakai kendaraan biasa (Avanza dan sejenisnya) sebagai anchor metrik, bukan kontainer 20 ft?

---

## 1. Ringkasan

1. **Kontainer tetap anchor terbaik** karena dimensinya standar dan diam. Kendaraan biasa bisa menjadi **weak anchor**, tetapi bukan dengan mengukur kotak 3D penuh L/W/H.
2. **Dimensi yang stabil bukan panjang/lebar, melainkan tinggi.** Untuk Avanza gen-2 vs gen-3: L berubah **4,8%**, W **4,1%**, tetapi H hanya **0,3%** (1.695 vs 1.700 m). Ertiga H berubah **0,3%**, Agya **1,0%**, Xpander **2,9%**.
3. Karena itu, kendaraan biasa paling masuk akal dipakai sebagai **penggaris vertikal**: ukur tinggi bodi dari atap sampai kontak ban, bukan 8 sudut kotak.
4. Syarat agar <5%: kendaraan **≥80–100 px tinggi**, tampak depan/belakang, atap dan kontak ban terlihat, bukan top-down, dan diambil **median 10+ instance**. Pada 40–60 px, error 1 px sudah 1,7–2,5%.
5. Dari 5 kamera yang disaring, **BORR KM 03+400** dan **Priok KM 13+200** paling layak untuk mobil biasa. **Pluit, Belmera, dan Cawang tidak layak** untuk anchor mobil (terlalu tinggi/jauh, mobil kecil, oklusi); Cawang tetap terbaik untuk kontainer.

---

## 2. Screening kamera

Skor dari pemeriksaan visual contact sheet (Muse Spark 1.3):

| Kamera | Resolusi | Skor anchor mobil | Alasan |
|---|---|---:|---|
| **BORR KM 03+400** | 1024×768 | **7,5/10** | Mobil terisolasi, frontal, sebagian besar utuh; ada Avanza/Xenia dan Agya/Ayla yang jelas |
| **Priok KM 13+200** | 1280×720 | **6,5/10** | Frontal besar, roda depan terlihat; sampel mobil lebih sedikit, banyak truk box |
| Pluit KM 24+800 | 1280×720 | 3,5/10 | Macet, mobil kecil dan saling menutup; truk foreground terpotong |
| Cawang KM 00+500 | 1280×720 | 3,5/10 | Mobil 30–60 px, view belakang-atas; unggul untuk kontainer 20 ft |
| Belmera KM 25+200 | 1280×720 | 2,0/10 | Top-down murni, hanya atap+belakang; roda/sisi tidak terlihat |

**Konsekuensi:** untuk uji anchor mobil, pakai **BORR03 + Priok**. Untuk kontainer, tetap **Cawang**. Jangan memaksa Pluit/Belmera.

---

## 3. Mengapa kotak 3D penuh gagal untuk mobil biasa

- Panjang dan lebar sangat bergantung pada **generasi/varian**. Avanza gen-2 (2019) 4.190×1.660 m; gen-3 (2022) 4.395×1.730 m. Salah generasi = error 4–6% sebelum error piksel.
- Anotasi 8 sudut pada mobil 50–100 px tidak stabil; sisi bawah sering tertutup bumper/bayangan.
- Uji SVLD sebelumnya: pose GT + dimensi GT memberi f ~3,25%, tetapi begitu kontak otomatis dipakai, error melonjak ke puluhan persen. Bottleneck-nya pose/kontak, bukan solver.
- Model/year tidak bisa dipastikan dari crop 50 px. Memaksakan dimensi pabrikan model tertentu justru menambah bias sistematis.

---

## 4. Metode yang diusulkan: H-Ruler

### 4.1 Prinsip

Untuk kendaraan yang berdiri di jalan datar, tinggi H adalah segmen vertikal dari kontak ban ke atap. Dengan kamera yang sudah dikalibrasi (f, pitch, yaw), satu segmen vertikal sudah cukup untuk menentukan skala:

```text
H_px = v_ground - v_roof
Z    = f * H / H_px              (aproksimasi kecil; proyeksi penuh di kode)
h    = Z * (v_ground - v_horizon) / f
```

Dengan `H` dari prior model/kelas, setiap kendaraan memberi satu estimasi `h` (atau `f`, jika `h` diketahui). Median dari banyak kendaraan menekan noise piksel.

### 4.2 Kenapa tinggi, bukan lebar

| Model | n generasi | Rentang L | Rentang W | Rentang H |
|---|---:|---:|---:|---:|
| Avanza | 2 | 4,8% | 4,1% | **0,3%** |
| Ertiga | 2 | 3,0% | 2,3% | **0,3%** |
| Agya | 2 | 2,7% | 4,0% | **1,0%** |
| Xpander | 2 | 2,6% | 0,0% | **2,9%** |
| Innova | 2 | 0,5% | 1,1% | **0,0%** |

Sumber: `data/vehicle_dimensions_id.csv` (brosur pabrikan; entri belum terverifikasi ditandai).

**Implikasi:** kita tidak perlu tahu tahun pasti Avanza. Cukup tahu bahwa itu MPV Avanza/Xenia; H-nya 1,695–1,700 m. Error dimensi 0,3%, jauh di bawah error piksel.

### 4.3 Titik yang diukur

- **Roof center**: atap bodi, bukan roof rail/antena.
- **Ground contact**: titik ban menyentuh aspal, di tengah kendaraan; bukan bibir bumper atau bayangan.
- Ideal: kontak ban depan kiri/kanan terlihat; untuk view depan, pakai rata-rata kedua ban.
- Jangan pakai bbox mentah untuk final; bbox hanya untuk screening. Bbox bawah sering di bumper/bayangan, bukan ban.

### 4.4 Pemilihan instance

- Tinggi piksel **≥80 px** (≥100 px lebih baik).
- View depan atau belakang, bukan top-down.
- Atap dan kedua ban tidak terpotong/tertutup.
- Jalan datar; bukan tanjakan/rem mendadak.
- Ambil 10–20 instance per keluarga model; hitung median dan IQR `h`.
- Buang kendaraan yang jelas bermuatan berat/roof box.

### 4.5 Kalibrasi dan validasi

1. `f` dan pose dari **GeoCalib + median VP** (seperti pipeline kontainer).
2. Hitung `h_i` per kendaraan.
3. Median `h` adalah anchor kamera.
4. Bandingkan dengan kontainer 20 ft di scene yang sama (jika ada) atau dash fit.
5. Gate: median bias <5% dan IQR <5% → layak weak anchor. Jika >10% → hanya consistency check.

---

## 5. Protokol uji 5% (yang harus dijalankan)

1. Pilih BORR03 + Priok; ekstrak frame dan jalankan YOLO tracking.
2. Ambil 10 kendaraan terbesar per keluarga (MPV, hatchback, SUV).
3. Anotasi manual 2 titik: roof center + ground contact. Simpan `u,v`.
4. Jalankan H-Ruler dengan `f`/VP dari GeoCalib + median VP.
5. Hitung `h_i`, median, IQR, dan bandingkan dengan referensi.
6. Ulangi untuk keluarga model berbeda; cek apakah median konsisten.
7. Jika konsisten, gabungkan semua model sebagai **multi-model height anchor** (bundle median).
8. Laporkan per-instance error dan sensitivitas 1 px.

---

## 6. Batas

- Tinggi kendaraan berubah karena beban/suspensi: 1–3 cm (0,6–1,8%) umum; muatan berat bisa lebih.
- Roof rail/antena/body kit menambah 2–5 cm jika ikut terukur.
- Horizon/VP error langsung menggeser `h`; pitch harus dari median VP, bukan gravity GeoCalib.
- Pada 50 px, 1 px = 2%; anotasi 2 px sudah 4%. Karena itu gate 80–100 px.
- Model keluarga harus benar (MPV vs SUV vs hatchback). Salah kelas = error 5–15%.
- Ini **bukan** anchor untuk penegakan ODOL; hanya screening/kalibrasi awal.
- Kontainer 20 ft tetap referensi utama (0,2–2%).

---

## 7. Berkas

- `data/vehicle_dimensions_id.csv` — dimensi pabrikan per generasi.
- `scripts/summarize_vehicle_dimensions.py` — ringkasan rentang L/W/H.
- `scripts/scan_vehicle_frequency.py` — YOLO tracking + crop kandidat.
- `out/vehicle_anchor_scan/borr03_full/` — hasil scan BORR03.
- `out/vehicle_anchor_scan/priok_test60/` — sampel Priok.
- `out/vehicle_anchor_scan/candidates/` — crop kandidat yang diperbesar.

---

## 8. Hasil scan BORR03

Video 219 detik, 869 sampel (4 fps), YOLO11n + ByteTrack:

| Kelas | Track | `max_h >= 80 px` |
|---|---:|---:|
| Car | 73 | **7** |
| Bus | 9 | 5 |
| Truck | 5 | 4 |
| **Total** | **99** | 16 |

Dari 73 track mobil, hanya **7** yang ≥80 px dan **23** yang ≥45 px. Artinya: kendaraan biasa memang sering lewat, tetapi **instance yang layak anchor jarang** — sekitar 3% dari track mobil.

### 8.1 Kandidat terbaik (BORR03)

| Track | t | Model (vision) | H pabrik | `H_px` | View | Catatan |
|---|---:|---|---:|---:|---|---|
| **#1411** | 120,9 s | Innova (Zenix-like) | 1,795 m | **123** | depan 3/4 | atap + sunroof + ban depan jelas |
| **#2** | 0,0 s | **Avanza/Xenia** | 1,695 m | **100** | depan 3/4 | atap + kontak ban jelas, tidak terpotong |
| **#1666** | 142,8 s | **Avanza/Xenia** putih | 1,695 m | **84** | depan 3/4 | atap + ban cukup jelas |
| #1265 | 120,4 s | Rush/Terios | 1,685 m | 83 | depan 3/4 | cadangan |
| #1783 | 162,4 s | Ertiga/XL7 | 1,690 m | 88 | depan 3/4 | cadangan |

Model yang paling sering muncul (23 tile yang bisa dibaca): **Avanza/Xenia 3**, **Agya/Ayla 3**, Ertiga/XL7 2, Rush/Terios 2, Innova 1. MPV kecil Toyota/Daihatsu mendominasi; tidak ada satu model yang dominan mutlak.

### 8.2 Uji awal H-Ruler pada 5 kandidat

Memakai `v_h = 155` (horizon dari dash fit BORR03: f=1156,45; pitch=11,24°), `H` pabrik, dan bbox atas/bawah mentah:

| Track | Model | `H_px` | `h_est` |
|---|---|---:|---:|
| #1411 | Innova | 122,5 | 5,51 m |
| #2 | Avanza/Xenia | 99,6 | 5,21 m |
| #1666 | Avanza/Xenia | 84,4 | 5,48 m |
| #1265 | Rush/Terios | 83,0 | 5,21 m |
| #1783 | Ertiga/XL7 | 87,8 | 5,30 m |

**Median 5,30 m; rentang 5,21–5,51 m (5,7%).** Lima kendaraan dari empat keluarga model berbeda memberi tinggi kamera yang hampir sama. Ini bukti bahwa **rasio tinggi kendaraan** adalah anchor yang konsisten, bukan panjang/lebar.

### 8.2.1 Joint solve 16 kendaraan BORR03

Kalau `v_h` tidak dipaku, tinggi kamera dan horizon bisa dicari bersama dari banyak kendaraan:

```text
h + a_i v_h = a_i v_b_i,   a_i = H_i / (v_b_i - v_t_i)
```

Dengan 16 mobil BORR03 (Avanza, Innova, Ertiga, Rush, Agya, Sigra, SUV) dan `H` pabrik:

| Metode | `h` | `v_h` | Rentang `h_i` |
|---|---:|---:|---:|
| Least squares | **5,78 m** | 135,3 | — |
| Min-MAD robust | **5,98 m** | 125,5 | 5,71–6,47 m |
| Dash fit BORR03 | 6,297 m | 155,0 | — |

Selisih median kendaraan vs dash fit: **5–8%**. Ini **pilot**, bukan gate 5% final: masih pakai bbox mentah dan label model dari vision. Tetapi arahnya benar — 16 kendaraan dari model berbeda memberi skala yang konsisten tanpa kontainer.

Tetapi skala absolutnya masih sensitif:

- `v_h=100` → median 6,32 m (rentang 7,1%).
- Bbox dipendekkan 10% (bayangan/bumper) → median 5,89 m.
- Dash fit BORR03 memberi `h=6,297 m`; selisih ~19% terhadap bbox mentah. Dash fit ini sendiri underdetermined (satu garis putus-putus), jadi belum bisa dipakai sebagai GT.

### 8.3 Cek bias bbox di Cawang (kontainer sebagai referensi)

Cawang punya `f=1082,58; pitch=2,432°; h=8,876 m` (anchor kontainer 20 ft). Pada 70 bbox mobil dari 6 frame:

| Metode | `h` median | Selisih vs 8,876 |
|---|---:|---:|
| Bbox mentah + `H=1,695` | **6,94 m** | **−21,8%** |
| Bbox dipendekkan 10% | ~7,7 m | −13% |
| Bbox dipendekkan 20% | ~8,7 m | −2% |

**Kesimpulan:** bbox YOLO mentah **tidak cukup**; bagian bawah bbox sering masuk bayangan/bumper dan bagian atas bisa kena antena/roof rail. Anotasi manual 2 titik (atap bodi + kontak ban) adalah wajib. Setelah bias ini dikoreksi, H-Ruler konsisten.

### 8.4 Priok (scan penuh 600 detik, 1 fps)

| Kelas | Track | `max_h >= 80 px` |
|---|---:|---:|
| Car | 28 | **14** |
| Bus | 3 | 1 |
| Truck | 4 | 4 |
| **Total** | **41** | 19 |

Dari 14 track "car" ≥80 px, **7 sebenarnya truk box** dan **3 van**; hanya 4 MPV. Kandidat mobil terbaik:

| Track | t | Model (vision) | `H_px` | Catatan |
|---|---:|---|---:|---|
| **#1592** | 573 s | Xpander | 119 | depan, grille Dynamic Shield, atap+ban depan |
| **#401** | 294 s | Sigra/Calya merah | 99 | depan, atap+ban sebagian |
| #1175 | 409 s | Innova (marginal) | 186 | besar, gelap/miring |
| #63 | 31 s | Xpander (gelap) | 86 | atap mepet, ban tidak jelas |

**Avanza/Xenia: 0 instance jelas di Priok.** Priok berguna untuk uji Xpander/Sigra dan uji negatif (banyak truk salah kelas), bukan sumber utama Avanza.

Catatan: joint solve 4 MPV Priok **tidak stabil** (`h=2,0 m`, tidak fisik) karena hanya 4 kendaraan dan jaraknya mirip. Jangan pakai <5 kendaraan dengan rentang jarak sempit; BORR03 punya 16 kendaraan dengan jarak bervariasi.

---

## 9. Putusan sementara

1. **BORR03 adalah video terbaik** untuk uji anchor Avanza-class; Priok kedua (tanpa Avanza jelas, tetapi punya Xpander/Sigra).
2. **Avanza/Xenia ada dan bisa diidentifikasi** (#2, #1666), tetapi hanya 1–2 instance yang benar-benar jelas per 219 detik.
3. **Gunakan tinggi H, bukan L/W/H penuh.** H stabil 0,3–3% antar generasi; L/W berubah 4–5%.
4. **Joint solve 16 kendaraan BORR03** memberi `h=5,78–5,98 m`, hanya 5–8% dari dash fit `6,297 m`. Ini pilot yang menjanjikan.
5. **Jangan pakai bbox mentah** untuk final; anotasi 2 titik (roof center + ground contact). Bbox mentah bias −22% di Cawang.
6. **Uji berikutnya:** anotasi manual 3 kandidat teratas (#1411, #2, #1666), hitung `h_i`, bandingkan dengan kontainer Cawang. Target: median bias <5%, IQR <5%.

---

## 10. Uji UrbanOmniDetect-2 (30 Nov 2026)

Model: `urbanomnidetect_v2_s_640.pt` (9,9M parameter, YOLO26 + Pose26 head), CPU, `imgsz=960`, frame penuh BORR03 t=0.

### 10.1 Hasil deteksi

- Avanza terdeteksi **conf 0,871**, 8 sudut cuboid (0–3 kontak tanah, 4–7 atap).
- Visual: **8/10**; quad bawah di bemper/ban, quad atas di atap, yaw/scale masuk akal.
- **Temuan penting:** bbox tracker #2 (`248,8,361,4–357,0,461,0`) **terpotong di atap** dan melebar ke bayangan. Model memberi box penuh `305,330–396,414`. Crop tracker A dan box model B adalah **mobil yang sama**.
- Urutan t=0 → 0,4 → 0,8 s: cuboid tumbuh konsisten (Hpx 58 → 77,6 → 98,8). Di t=0,8 mobil keluar tepi kiri-bawah.
- Crop ketat gagal (person/zebra); model butuh konteks frame penuh.

### 10.2 PnP satu frame (8 sudut + dimensi Avanza)

| Frame | Dimensi | f (px) | h (m) | RMS |
|---|---|---:|---:|---:|
| t=0 | gen-2 | 760 | 4,30 | 1,52 px |
| t=0 | gen-3 | 770 | 4,35 | 1,68 px |
| t=0,4 | gen-2 | 990 | 5,03 | 2,26 px |
| t=0,4 | gen-3 | 1.040 | 5,26 | 2,40 px |

RMS rendah, tetapi **f/h tidak unik** (single-cuboid ambiguity).

### 10.3 Bundle multi-frame (t=0 + t=0,4)

Grid f/h + refine least-squares, shared camera, pose per frame:

| Dimensi | Perm | f (px) | h (m) | Pitch | Yaw | RMS |
|---|---|---|---:|---:|---:|---:|
| gen-2 | [3,0,1,2] | 1.483 | 7,36 | 9,23° | 11,78° | **2,67 px** |
| gen-3 | [3,0,1,2] | 1.563 | 7,69 | 8,98° | 12,18° | 2,67 px |
| gen-2 | [1,2,3,0] | 1.713 | 8,29 | 9,31° | −8,61° | 3,03 px |

Masih ada **beberapa minimum** dengan RMS mirip; f/h belum terpisah. Cuboid model bagus sebagai pose prior, bukan kalibrasi metrik.

### 10.4 Mesh fitting ulang di crop yang benar

Crop penuh dari box UrbanOmniDetect (offset 281,306; 139×132), mask GrabCut, dimensi Avanza gen-2:

| Kamera | IoU | Chamfer | X | Y | Z0 | Visual |
|---|---:|---:|---:|---:|---:|---:|
| f=860, h=6,7 | **0,838** | **6,68 px** | 28,82 | 8,55 | 0,25 | **8/10** |
| f=1156,45, h=6,297 | 0,709 | 15,31 px | 29,40 | 7,21 | 0,00 | 5/10 |

Preferensi **f=860/h=6,7 tetap bertahan** setelah crop diperbaiki; jadi bukan sekadar artefak bbox terpotong. Tetapi IoU turun dari 0,874 (crop terpotong) ke 0,838 karena atap penuh sekarang terlihat dan kotak tidak bisa mengikuti lengkung atap/kap.

Pemeriksaan visual independen: mesh f=860/h=6,7 **8/10** (kotak rapat ke bemper, sisi, atap), dash f=1156/h=6,297 **5/10** (kotak kebesaran, mobil “tenggelam”). Cuboid UrbanOmniDetect juga **8/10**. Dua sumber berbeda setuju: **f≈860, h≈6,7**.

### 10.5 Putusan

1. **UrbanOmniDetect-2 layak dipakai** untuk deteksi + pose prior + koreksi bbox; visual 8/10, calibration-free, CPU.
2. **Bukan sumber f/h metrik** dari PnP/bundle: single-frame dan multi-frame sama-sama punya beberapa minimum. Tetapi sebagai **cross-check pose**, cuboid-nya mendukung mesh f=860/h=6,7.
3. **f≈860/h≈6,7** konsisten di mesh fitting crop benar dan di cuboid model; dash fit f=1156/h=6,297 ditolak visual (5/10). Ini bukti konvergen, bukan GT.
4. Langkah berikutnya: **multi-kendaraan** (3–5 Avanza/Xpander) dengan mesh f=860/h=6,7; jika semua konsisten, baru bisa klaim <5% terhadap kamera BORR03. Untuk absolut, tetap perlu satu referensi fisik (kontainer/lebar lajur/tinggi kamera survei).

### 10.6 Berkas

- `out/vehicle_anchor_scan/urbanomnidetect/` — frame, overlay cuboid, `pnp_results.json`, `bundle_results.json`, `grid_results.json`.
- `scripts/test_urbanomni_pnp.py` — PnP satu frame.
- `scripts/bundle_urbanomni_pnp.py` — bundle multi-frame.
- `scripts/grid_urbanomni_camera.py` — grid f/h + refine.
- `scripts/mesh_fit/run_borr03_vehicle.py` — case `avanza_t0_full`.

---

## 11. Validasi Cawang dengan GT dashfit (30 Nov 2026)

**Tujuan:** uji apakah mesh fitting kendaraan biasa bisa mereproduksi kamera GT Cawang: **f=1082,58 px, pitch=2,432°, yaw=0,271°, h=8,876 m**.

**Objek:** mobil Cawang t=0, bbox UrbanOmniDetect `774,547–865,644` (h≈97 px), crop 139×145, mask GrabCut, dimensi Avanza gen-2. Model vision: MPV Honda (BR-V/Mobilio) atau Avanza-class; keyakinan model rendah–sedang.

### 11.1 Hasil

| Varian | f (px) | h (m) | IoU | Chamfer | Visual |
|---|---:|---:|---:|---:|---:|
| **GT fixed** | 1.082,6 | 8,876 | 0,868 | 5,93 px | **8/10** |
| f bebas, h GT | **1.561** (+44%) | 8,876 | 0,895 | 4,53 px | 8–8,5/10 |
| f GT, h bebas | 1.082,6 | **9,610** (+8,3%) | 0,880 | 5,17 px | 5/10 |
| BR-V dims, f bebas | 1.540 (+42%) | 8,876 | 0,897 | 4,54 px | — |

**Temuan:** free-f +44% **hampir tidak terlihat bedanya** dari GT; free-h +8,3% justru **terlihat mengambang** (5/10) tetapi IoU-nya (0,880) lebih tinggi dari GT (0,868). Artinya **IoU/Chamfer tidak cukup untuk memilih f/h**. GT tetap kotak yang paling masuk akal, tetapi mesh bebas tidak bisa membuktikan/menolaknya.

### 11.2 H-Ruler dari 8 sudut UrbanOmniDetect

Menggunakan tinggi rata-rata quad atas–bawah model, horizon GT `v_h=314,02`:

| `H` diasumsikan | `h_est` | Error vs 8,876 |
|---|---:|---:|
| 1,677 (BR-V) | 8,01 | −9,7% |
| 1,695 (Avanza) | 8,10 | −8,8% |
| 1,700 (Mobilio) | 8,12 | −8,6% |

**Bias −9%** konsisten dengan kecurigaan bahwa quad kontak tanah model berada di atas kontak ban sebenarnya (atau quad atap terlalu tinggi). H-Ruler dari cuboid model belum <5%.

### 11.3 Putusan Cawang

1. **Mesh fitting kendaraan biasa gagal mereproduksi GT Cawang.** Free-f dan free-h bergeser jauh untuk kenaikan IoU yang kecil; visual free-h bahkan lebih buruk dari GT.
2. **Jangan pakai f=860/h=6,7 BORR03 sebagai pengganti dash fit.** Validasi Cawang menunjukkan bias yang sama: siluet kotak tidak mengunci f/h.
3. **Dash fit Cawang tetap referensi terbaik.** Kontainer 20 ft tetap anchor utama.
4. **H-Ruler −9%** menunjukkan jalur tinggi masih punya bias sistematis dari keypoint model; perlu refinement tepi/kontak ban sebelum bisa <5%.
5. Untuk membuat kendaraan biasa layak: **multi-kendaraan beda kedalaman + constraint gerak/dimensi**, atau **parametric car mesh/edge** yang memberi optimum tajam. Satu kotak + satu mask tidak cukup.

### 11.4 Berkas Cawang

- `out/vehicle_anchor_scan/cawang_vehicle/` — crop, mask, kandidat.
- `out/vehicle_anchor_scan/cawang_vehicle/mesh_fit/` — `gtcam`, `freef`, `freeh`.
- `scripts/mesh_fit/run_cawang_vehicle.py` — pipeline Cawang.
- `scripts/mesh_fit/render_vehicle_fit.py --case-dir ...` — overlay bersih.

---

## 12. Auto-calibration GeoCalib + median VP + anchor kendaraan (30 Nov 2026)

**Tujuan:** uji pipeline yang diminta: `f` dari GeoCalib, pitch/yaw dari median VP, skala metrik `h` dari kendaraan yang diketahui. Box kendaraan dari **UrbanOmniDetect-2**. Pembanding: GT dash fit Cawang `f=1082,58; pitch=2,432°; yaw=0,271°; h=8,876 m`.

### 12.1 Input

- **GeoCalib 8 median temporal:** `f=940,58 px` (single), `938,28 px` (multi-frame shared).
- **GeoCalib 6 frame probe mentah:** `874,7-984,6 px`, median `932,88 px`.
- **Median VP 8 median:** `(651,48; 312,41)`. **6 probe:** `(652,93; 309,94)`.
- **Kendaraan:** t=0 `car0`, bbox UrbanOmniDetect `773,77,546,62-864,84,643,83`, conf `0,873`. Model vision: MPV Honda BR-V/Mobilio/Avanza-class (keyakinan rendah-sedang). `H=1,695 m`; sensitivitas `1,677-1,700 m`.
- **Kendaraan kedua:** t=120 `car0`, bbox `774,31,562,01-877,90,664,76`, conf `0,857`; untuk cek konsistensi `h`.

### 12.2 Height ruler: jangan rata-ratakan 4 sudut

8 sudut UrbanOmniDetect adalah box semantik: top face = atap, bottom = bemper/ban. Sisi depan atap lebih rendah dari puncak atap, jadi rata-rata 4 edge vertikal bias rendah. Yang benar: pakai **edge vertikal di bawah puncak atap** (rear face, kp1/kp2 untuk mobil depan).

| Ruler | tinggi px | `h` (m) | error vs 8,876 |
|---|---:|---:|---:|
| rata-rata 4 edge | 64,52 | 8,138 | -8,3% |
| **rear face / roof peak (kp1,kp2)** | **56,10 / 56,41** | **8,707** | **-1,9%** |
| front face (kp0,kp3) | 72,66 / 72,90 | 7,698 | -13,3% |
| bbox 2D | 97,21 | 5,779 | -34,9% |

Dua kendaraan berbeda: t=0 `h=8,707`, t=120 `h=8,728`; **spread 0,24%**. Artinya ruler ini stabil; sisa bias -1,9% masih dalam ketidakpastian model/tinggi kendaraan (H=1,73 m memberi `h=8,89`).

### 12.3 Hasil vs GT

| Varian | f (px) | Δf | pitch | Δpitch | yaw | Δyaw | h (m) | Δh | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **GT dash fit** | 1.082,58 | 0 | 2,432 | 0 | 0,271 | 0 | 8,876 | 0 | referensi |
| **Geo8 + VP8 + h_roofpeak** | **940,58** | **-13,12%** | 2,897 | +0,465 | 0,698 | +0,427 | **8,707** | **-1,90%** | f gagal; pose/h lulus |
| Geo8 + VP8 + h_mean | 940,58 | -13,12% | 2,897 | +0,465 | 0,698 | +0,427 | 8,138 | -8,32% | f/h gagal |
| Geo8 + VP8 + h_front | 940,58 | -13,12% | 2,897 | +0,465 | 0,698 | +0,427 | 7,698 | -13,27% | f/h gagal |
| Geo8 + VP8 + h_bbox | 940,58 | -13,12% | 2,897 | +0,465 | 0,698 | +0,427 | 5,779 | -34,89% | f/h gagal |
| Geo multi + VP8 + h_roofpeak | 938,28 | -13,33% | 2,904 | +0,472 | 0,700 | +0,429 | 8,707 | -1,90% | f gagal; pose/h lulus |
| Geo6 raw + VP6 + h_roofpeak | 932,88 | -13,83% | 3,072 | +0,640 | 0,793 | +0,522 | 8,707 | -1,90% | f gagal; pose/h lulus |
| GT f + VP8 + h_roofpeak | 1.082,58 | 0 | 2,517 | +0,085 | 0,607 | +0,336 | 8,707 | -1,90% | semua lulus |
| **Geo+Any50 + VP8 + h_roofpeak** | **1.076,14** | **-0,60%** | 2,532 | +0,100 | 0,611 | +0,340 | **8,707** | **-1,90%** | **semua lulus** |
| AutoCalib 15 s (existing) | 995,48 | -8,05% | 2,916 | +0,484 | -0,601 | n/a* | 7,388 | -16,76% | f/h gagal |

`*` yaw existing memakai konvensi tampilan yang berlawanan; magnitudo error ~0,33°.

**Bacaan:** pose dari median VP lulus (<0,5°). `h` dari kendaraan lulus dengan rear-face ruler. **f GeoCalib gagal -13,1%**; ini bukan kesalahan kecil, dan tidak bisa ditutup oleh anchor kendaraan.

### 12.4 Image fit vs jarak metrik

Mesh fitting mobil yang sama, kamera tetap, hanya posisi (`X,Y,Z0`) yang dicari:

| Varian | f | h | `f*h` | Δ`f*h` | X mobil (m) | ΔX | IoU | Visual |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **GT** | 1.082,58 | 8,876 | 9.609 | 0 | **30,78** | 0 | 0,868 | 8/10 |
| **Auto Geo + h_roofpeak** | 940,58 | 8,707 | 8.190 | **-14,77%** | **26,42** | **-14,17%** | 0,824 | 7/10 |
| Auto Geo + h_mean | 940,58 | 8,138 | 7.654 | -20,34% | 24,82 | -19,37% | 0,777 | 6,5/10 |
| Auto + free f | 1.583,78 | 8,707 | 13.790 | +43,51% | 42,03 | +36,54% | **0,905** | 8,5/10 (overfit) |
| Auto + free h | 940,58 | 9,906 | 9.317 | -3,03% | 29,28 | -4,88% | 0,859 | 7,5/10 |
| **Geo+Any50 + h_roofpeak** | 1.076,14 | 8,707 | 9.370 | -2,49% | **29,94** | **-2,72%** | 0,854 | **8/10** |

**Temuan kunci:** image fit hanya mengunci **`f*h` (skala jarak)**, bukan f dan h terpisah.
- GeoCalib f rendah ditebus dengan **memindahkan mobil 14% lebih dekat** (30,78 -> 26,42 m); IoU turun hanya 0,868 -> 0,824.
- `free f` naik ke **1.584** dan IoU **0,905** (lebih tinggi dari GT), tetapi mobil ditaruh 42 m — jelas salah.
- `free h` naik ke **9,906** untuk memulihkan `f*h`, tetapi kontak tanah/atap jadi tidak konsisten.
- Jadi **IoU/Chamfer tidak boleh dipakai memilih f/h**.

### 12.5 Cross-check kontainer 20 ft

Kamera statis, jadi parameter dari mobil t=0 berlaku ke kontainer t=247. Template ISO `L=6,058; W=2,438; H=2,591`.

| Kamera | f | h | IoU | X (m) | ΔX | Z0 (m) | ΔZ0 | Visual |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **GT dash fit** | 1.082,58 | 8,876 | 0,973 | 27,51 | 0 | 1,763 | 0 | 9,5/10 |
| Auto Geo + h_roofpeak | 940,58 | 8,707 | 0,946 | 25,13 | **-8,6%** | 1,222 | **-0,54 m** | 7,5/10 |
| Auto Geo + h_mean | 940,58 | 8,138 | 0,929 | 24,11 | -12,4% | 1,001 | -0,76 m | 6,5/10 |
| GT f + h_roofpeak | 1.082,58 | 8,707 | 0,972 | 27,43 | -0,3% | 1,564 | -0,20 m | 9/10 |
| **Geo+Any50 + h_roofpeak** | 1.076,14 | 8,707 | 0,972 | 27,48 | **-0,1%** | 1,505 | -0,26 m | **9-9,5/10** |

**Ini validator yang jujur.** Auto f=940/h=8,7 menaruh kontainer **2,38 m terlalu dekat** dan **0,54 m terlalu rendah**, walaupun IoU 0,946 terlihat "hampir benar". Dengan f GT + h kendaraan, kontainer hampir persis (X -0,08 m; Z0 -0,20 m). Jadi:
- **h kendaraan bagus**;
- **f GeoCalib yang merusak**;
- kontainer jauh lebih sensitif daripada mobil kecil untuk menguji f.

### 12.6 Kenapa kendaraan tidak bisa menggantikan kontainer untuk f

- Objek vertikal dengan tinggi `H` yang diketahui hanya memberi **h**:
  `h = H (v_bottom - v_h) / (v_bottom - v_top)`. f saling menghapus.
- Lebar lajur di satu baris juga hanya memberi **h**:
  `W_px = W (v - v_h) / h`. f saling menghapus.
- Untuk mendapat **f**, perlu **bentang yang diketahui sepanjang sumbu optik** (kedalaman): panjang/sisi kontainer, atau periode dash. Panjang mobil sebenarnya juga bentang kedalaman, tetapi pada pandangan depan ia terpotong perspektif dan box 8 sudutnya kecil/noisy -> f tidak teridentifikasi (free f 1.584, free h 9,9).
- Jadi kendaraan adalah **anchor h**, bukan **anchor f**. Kontainer 20 ft / dash fit tetap anchor f.

### 12.7 Putusan

1. **Pose median VP layak:** pitch +0,47°, yaw +0,43° (lulus gate 2°).
2. **h kendaraan layak dengan rear-face/roof-peak ruler:** 8,707 (-1,9%); dua kendaraan sepakat dalam 0,24%. Jangan pakai rata-rata 4 sudut (-8,3%) atau bbox (-34,9%).
3. **f GeoCalib tidak layak:** 940,58 (-13,1%). Kamera auto menaruh mobil 14% lebih dekat dan kontainer 9% lebih dekat. Tidak boleh dipakai untuk jarak/kecepatan absolut.
4. **Kendaraan tidak bisa menggantikan kontainer untuk f.** Ia bisa menggantikan peran **h** (yang selama ini diambil dari dash/prior).
5. **Jalur yang layak:** f dari fusi GeoCalib+AnyCalib (1.076,14; -0,6%) + h kendaraan (8,707; -1,9%) -> semua gate lulus, mobil X 29,94 m (-2,7%), kontainer X 27,48 m (-0,1%), Z0 -0,26 m. Validasi visual: mobil 8/10 (seri GT), kontainer 9-9,5/10 (seri GT). Ini pipeline otomatis yang tidak memakai dash fit, tetapi tetap butuh **dua sumber f**; kendaraan hanya memasok h.
6. **Gate baru:** jangan terima f/h dari IoU siluet saja. Uji silang ke kontainer 20 ft (atau objek dengan bentang kedalaman diketahui) sebelum klaim kalibrasi.

### 12.8 Berkas

- `scripts/calib_compare/cawang_vehicle_autocalib.py` — hitung varian, h ruler, cross-check, distance scale.
- `scripts/calib_compare/run_urbanomni_probe6.py` — UrbanOmniDetect pada 6 frame probe.
- `out/vehicle_anchor_scan/autocalib_vehicle/` — `urbanomni_probe6.json`, `vp_probe6.json`, GeoCalib 6 frame, `autocalib_vehicle_summary.json`, `autocalib_vehicle_variants.csv`, `autocalib_vehicle_distance.csv`.
- `scripts/mesh_fit/run_cawang_vehicle.py` — kini mendukung `--f/--pitch/--yaw/--h/--vp`.
- `scripts/mesh_fit/run_cawang_20ft_auto.py` — cross-check kontainer.
- `out/vehicle_anchor_scan/cawang_vehicle/mesh_fit/` — `auto_geo_hpeak`, `auto_geo_hmean`, `auto_freef`, `auto_freeh`, `auto_fusion_hpeak`.
- `out/mesh_fit/cawang_20ft/` — `auto_vehicle_hpeak`, `auto_vehicle_hmean`, `auto_vehicle_gtf`, `auto_fusion_hpeak`.

---

## 13. Anchor kendaraan tanpa merek: prior tinggi generik + median multi-frame (30 Nov 2026)

**Tujuan:** uji metode praktis yang tidak perlu identifikasi merek. Cukup kelas bodi — atau bahkan prior generik — lalu hitung `h` per kendaraan dan ambil median robust per frame/antar-frame.

### 13.1 Metode

- **Deteksi:** 20 kendaraan dari 6 frame Cawang (t=0, 120, 240, 360, 480, 570), UrbanOmniDetect-2.
- **Filter:** conf ≥ 0,4; bbox ≥ 40 px; di dalam frame; rear-edge ≥ 22 px; `h` 5–12 m.
- **Ruler:** rear face `kp1/kp2` (ground) → `kp5/kp6` (roof); horizon median VP8 `312,41`.
- **Prior tinggi:** MPV 1,695; MPV besar 1,795; SUV 1,70; sedan 1,45; hatchback 1,50; pickup 1,80; van 1,90. Label kombinasi → rata-rata. Baseline **generik H=1,70** untuk semua.
- **Agregasi:** weighted median (bobot ~ bbox height²), robust MAD 2,5, median per frame, median antar-frame.

### 13.2 Hasil `h`

| Metode | `h` (m) | Error vs 8,876 |
|---|---:|---:|
| Class-prior weighted median (n=16) | **8,753** | **-1,39%** |
| Median of per-frame medians | 8,784 | -1,04% |
| High/medium class confidence (n=8) | 8,753 | -1,39% |
| **Fully class-free: generic H=1,70 + robust filter (n=18)** | **8,753** | **-1,39%** |
| Generic H=1,70, all 20 tanpa robust filter | 9,081 | +2,31% |

Per-frame median: **t0 8,859; t120 8,753; t240 9,491; t360 8,663; t480 8,641; t570 8,814**. t240 adalah outlier (+6,9%) karena hanya 1 anchor lolos robust filter; median antar-frame tetap 8,784.

**Temuan kunci:** merek **dan kelas bodi tidak wajib**. Prior generik H=1,70 + robust median memberi hasil yang sama dengan prior kelas (8,753). Yang penting:

1. **Rear-face ruler**, bukan rata-rata 4 sudut.
2. **Robust filter (MAD)** untuk membuang outlier.
3. **Agregasi multi-frame/multi-kendaraan**.

Sebaran per kendaraan besar (8,28–10,11 m); satu kendaraan tidak bisa dipercaya. **Median yang membuat akurat**, bukan ketepatan satu box. t240 menunjukkan risiko satu frame: 9,49 (+6,9%). Minimal 3 frame/anchor.

### 13.3 Pipeline lengkap: f fusion + h generik

| Parameter | Nilai | GT | Error |
|---|---:|---:|---:|
| `f` | 1.076,14 | 1.082,58 | **-0,60%** |
| `pitch` | 2,532° | 2,432° | +0,10° |
| `yaw` | 0,611° | 0,271° | +0,34° |
| `h` | **8,753** | 8,876 | **-1,39%** |
| X mobil | 30,04 m | 30,78 m | -2,40% |
| X kontainer | 27,48 m | 27,51 m | **-0,1%** |
| Z0 kontainer | 1,550 m | 1,763 m | -0,21 m |

Mesh car IoU 0,856; container IoU 0,972. Visual: car ~8/10, container ~9/10. **Semua gate lulus.**

### 13.4 Batas

- Prior generik H=1,70 cocok karena armada Cawang didominasi MPV/SUV. Di scene yang didominasi sedan/hatchback/truk, prior harus disesuaikan; kalau tidak, median bias 1:1.
- Kelas bodi dari vision model pada crop 40–100 px; confidence medium/low. Hasil median tidak sensitif karena prior generik sudah cukup.
- Satu frame tidak cukup: t240 9,49 (+6,9%). Butuh ≥3 frame/anchor dan sebaran kedalaman.
- 20 deteksi ini semuanya mobil penumpang; truk/van belum diuji. Truk/van perlu prior sendiri atau dikeluarkan.
- Validasi baru 1 kamera, siang. Malam/hujan/kamera lain belum.
- `f` tetap dari fusi GeoCalib+AnyCalib/kontainer; kendaraan hanya memasok `h`. Fully vehicle-only `f` belum terpecahkan.

### 13.5 Rata-rata per kelas (hierarchical)

| Agregasi | h (m) | Error vs 8,876 |
|---|---:|---:|
| Global robust weighted median | 8,753 | -1,39% |
| **Class-wise: median dalam kelas → median antar-kelas (semua)** | **8,859** | **-0,19%** |
| Class-wise: median dalam kelas → median antar-kelas (setelah robust filter) | 8,814 | -0,70% |
| Class-wise: count-weighted mean of class means (semua) | 9,100 | +2,52% |
| Class-wise: count-weighted mean (robust) | 8,839 | -0,42% |

**Baca:** rata-rata per kelas **bisa lebih baik** dari global median, asal pakai **median dalam kelas** dan **median antar-kelas** — bukan mean biasa atau count-weighted mean. Count-weighted mean mentah +2,52% karena kelas SUV punya 4 kendaraan dengan h tinggi (mean 9,645); median antar-kelas kebal terhadap itu.

**Rekomendasi:** default `median(h_i | class) -> median(class medians)`, fallback ke global robust median saat class confidence rendah. Ini menjaga prior kelas tanpa "asal menyamakan".

### 13.6 Berkas

- `scripts/calib_compare/cawang_bodyclass_anchor.py` — agregasi h, robust filter, plot.
- `scripts/calib_compare/make_bodyclass_sheets.py` — contact sheet untuk label kelas.
- `out/vehicle_anchor_scan/autocalib_vehicle/bodyclass_labels.json` — label kelas bodi.
- `out/vehicle_anchor_scan/autocalib_vehicle/bodyclass_anchor_summary.json` — ringkasan.
- `out/vehicle_anchor_scan/autocalib_vehicle/bodyclass_anchor.png` — plot h per kendaraan/frame.
- `out/vehicle_anchor_scan/cawang_vehicle/mesh_fit/cawang_t0_car0_avanza_auto_fusion_bodyclass/` — overlay mobil.
- `out/mesh_fit/cawang_20ft/auto_fusion_bodyclass/` — overlay kontainer.

---

## 14. Uji model pretrain untuk kelas bodi (30 Nov 2026)

**Tujuan:** cek apakah model body-class pretrain bisa menggantikan label manual/VLM untuk prior tinggi `H` di Cawang. Ini uji transfer, bukan training.

### 14.1 Setup

- 6 frame Cawang, 20 kendaraan yang sudah punya label manual/VLM (`bodyclass_labels.json`).
- Box acuan: UrbanOmniDetect-2 (`urbanomni_probe6.json`).
- Model dijalankan pada frame penuh; box prediksi dicocokkan ke box UrbanOmni dengan IoU, lalu kelasnya dibandingkan per **height group**:
  - `low`: sedan/hatchback
  - `mid`: MPV/SUV/MUV/crossover
  - `high`: van/LCV/pickup
  - `heavy`: truck/bus/minibus/tempo-traveller
- Metrik utama: group accuracy dan critical low-vs-mid accuracy. Label manual tetap medium/low, jadi angka ini indikatif.

### 14.2 Hasil UVH-26 (IISc)

Model resmi UVH-26: 14 kelas, CCTV India 1080p, ada `MUV` yang paling dekat dengan MPV Indonesia.

| Model | Input | Match | IoU | Group acc | Low-vs-mid | Acc conf ≥0,6 | Acc conf ≥0,7 |
|---|---:|---:|---:|---:|---:|---:|---:|
| YOLOv11-S | 1280 | 20/20 | 0,916 | 65,0% | 70,0% | 57,1% (n=7) | 60,0% (n=5) |
| YOLOv11-X | 1280 | 20/20 | 0,886 | 70,0% | 75,0% | 70,0% (n=10) | 75,0% (n=8) |
| **YOLOv11-X** | **1920** | **20/20** | **0,906** | **75,0%** | **80,0%** | **92,3% (n=13)** | **100% (n=11)** |
| YOLOv11-X | 2560 | 20/20 | 0,898 | 70,0% | 80,0% | 80,0% (n=15) | 76,9% (n=13) |
| YOLOv11-X crop 0,8/640 | 640 | 19/20 | 0,849 | 21,1% | 70,0% | 23,1% (n=13) | 50,0% (n=6) |

**Baca:**

- Box detector bagus (IoU 0,89–0,92), tetapi kelas body belum.
- **1920 adalah titik terbaik.** Conf ≥0,7 memberi **11/11 benar**, tetapi coverage hanya 55% dan subset yang lolos bias ke SUV. Conf ≥0,6: 12/13 benar (92,3%), coverage 65%.
- 2560 justru turun; crop ketat gagal total (banyak terbaca truck/bus) karena model kehilangan konteks jalan.
- Contoh: Avanza t=0 `SUV` 0,572 (benar); t=120 `MUV` 0,338 (benar); t=570 `SUV` 0,760 (benar). Tetapi t=360 MPV terbaca `Hatchback` 0,598 (salah), dan t=480 SUV terbaca `Sedan` 0,676 (salah).

### 14.3 Dampak ke `h`

Mengganti prior manual dengan prediksi UVH-26 X 1920:

| Konfigurasi | h global | Error | h class-wise | Error |
|---|---:|---:|---:|---:|
| Manual class-wise (baseline) | 8,753 | -1,39% | **8,859** | **-0,19%** |
| UVH conf ≥0,6, hanya yang lolos | 9,045 | +1,90% | 8,897 | +0,24% |
| UVH conf ≥0,7, hanya yang lolos | 9,082 | +2,32% | 8,991 | +1,29% |
| UVH conf ≥0,7 + generic fallback | 8,753 | -1,39% | 8,886 | +0,12% |
| UVH 2560 conf ≥0,7, hanya yang lolos | 9,449 | +6,45% | 9,286 | +4,62% |

**Baca:** subset UVH high-confidence memang presisi, tetapi **bias ke SUV** dan membuang MPV/hatchback. Kalau dipakai sendiri, `h` naik +1,3–+2,3%; di 2560 bisa +4,6–+6,5%. Generic fallback menyelamatkan angka, tetapi itu bukan bukti kelasnya bagus.

### 14.4 Model Indonesia 8 kelas

Checkpoint EfficientNetB4-CBAM dari `luthfiarifin/hybrid-envit-car-retrieval` (8 kelas: crossover, hatchback, mpv, offroad, pickup, sedan, truck, van). Training: foto listing OLX/Carmudi/Mobil123, bukan CCTV.

| Crop margin | Flip | Group acc | Mean confidence |
|---:|:---:|---:|---:|
| 0,0 | ya | **65,0%** | 0,617 |
| 0,1 | ya | 45,0% | 0,637 |
| 0,2 | ya | 55,0% | 0,663 |

Tanpa flip: 60%, 50%, 60%. **Tidak lebih baik dari UVH-26 X 1920.** Contoh kesalahan fatal: t=240 SUV terbaca `sedan` conf 0,991; t=0 MPV besar terbaca `van` 0,599. Domain web listing tidak transfer ke crop CCTV 40–100 px.

### 14.5 Putusan

1. **Model pretrain body-class ada, tetapi belum layak menjadi satu-satunya sumber prior `H`.** Detektor box-nya bagus; klasifikasi body-nya belum.
2. **UVH-26 YOLOv11-X @1920** adalah baseline terbaik: 75% group, 80% low-vs-mid, 100% pada conf ≥0,7 tetapi coverage 55% dan bias SUV.
3. **Model Indonesia 8 kelas** tidak menyelesaikan domain gap; akurasi 65% dan confidence tinggi bisa salah.
4. **Crop ketat gagal**; model butuh konteks frame penuh.
5. **Fine-tune classifier pada crop CCTV lokal tetap diperlukan.** Target minimal 85% group accuracy, dengan coverage yang cukup dan confusion low-vs-mid yang kecil. Label cukup 4 height group, bukan 8 body style.
6. `f` tetap dari fusi GeoCalib+AnyCalib/kontainer; `h` tetap dari rear-face ruler + robust class-wise median, dengan fallback global median saat class confidence rendah.

### 14.6 Sumber dan lisensi

- UVH-26: [huggingface.co/iisc-aim/UVH-26](https://huggingface.co/iisc-aim/UVH-26). Model Apache 2.0; varian YOLO tetap terikat AGPL-3.0 Ultralytics.
- Indonesian 8-class: [github.com/luthfiarifin/hybrid-envit-car-retrieval](https://github.com/luthfiarifin/hybrid-envit-car-retrieval). Checkpoint tersedia, tetapi repo tidak punya lisensi; README menyebut riset saja.

### 14.7 Berkas

- `scripts/calib_compare/test_uvh26_bodyclass.py` – uji UVH-26 pada Cawang, match IoU, metrik group, overlay.
- `scripts/calib_compare/test_idcar_bodyclass.py` – uji classifier Indonesia 8 kelas.
- `out/vehicle_anchor_scan/uvh26_bodyclass/uvh26_yolo11x_1920.json` – hasil terbaik.
- `out/vehicle_anchor_scan/uvh26_bodyclass/uvh26_model_comparison.json` – ringkasan semua varian.
- `out/vehicle_anchor_scan/uvh26_bodyclass/uvh26_model_comparison.png` – plot akurasi per varian.
- `out/vehicle_anchor_scan/uvh26_bodyclass/uvh26_h_impact.json` – dampak ke `h`.
- `out/vehicle_anchor_scan/uvh26_bodyclass/overlays/` – overlay manual vs prediksi.
- `out/vehicle_anchor_scan/bodyclass_models/idcar8_flip_summary.json` – hasil classifier Indonesia.

---

## 15. Satu kelas "tall passenger car" (30 Nov 2026)

**Ide:** jangan klasifikasi semua kendaraan ke 5 kelas bodi. Fokus ke satu kelas tinggi—**tall passenger car**—dan pakai kendaraan itu saja sebagai anchor `h`.

### 15.1 Kenapa tall, bukan SUV saja

Di 20 kendaraan Cawang:

| Kelompok | n | Share |
|---|---:|---:|
| Tall (MPV/SUV/MUV) | 15 | 75% |
| SUV saja | 4 | 20% |
| MPV saja | 5 | 25% |

SUV bukan yang paling banyak. Yang dominan adalah **tall car**. Tinggi MPV 1,695 m vs SUV 1,70 m hanya beda **0,3%**; sedan/hatchback 1,45–1,50 m beda **15–17%**. Jadi split yang penting adalah **tall vs low**, bukan SUV vs MPV. Memilih SUV saja membuang 11 tall car tanpa menambah akurasi `h`.

### 15.2 Metode

- **Kelas:** `tall` = MPV, SUV, MUV, crossover.
- **Prior:** `H=1,70 m` untuk semua tall car.
- **Selector:** UVH-26 YOLOv11-X @1920; terima hanya `SUV`/`MUV` di atas confidence threshold.
- **Ruler:** rear-face `kp1/kp2` → `kp5/kp6`.
- **Agregasi:** `h_i = h_lama * 1,70 / H_kelas_lama`; robust weighted median (MAD 2,5). Tidak ada class-wise median karena hanya satu kelas.
- **Fallback:** kalau anchor <3, pakai global robust median/generic.

### 15.3 Hasil

| Selektor | Conf | n | Coverage | Presisi tall | h all | h robust | Error |
|---|---:|---:|---:|---:|---:|---:|---:|
| Manual tall (semua) | — | 15 | 75% | 100% | 8,741 | **8,733** | **-1,61%** |
| SUV | ≥0,5 | 8 | 40% | 88% | 9,045 | 9,045 | +1,90% |
| SUV | ≥0,6 | 7 | 35% | 100% | 9,045 | 8,741 | -1,52% |
| SUV+MUV | ≥0,5 | 11 | 55% | 91% | 8,733 | **8,733** | **-1,61%** |
| SUV+MUV | ≥0,6 | 9 | 45% | 100% | 9,045 | 8,741 | -1,52% |

Baseline manual class-wise: **8,859** (-0,19%). Baseline generic: 8,753 (-1,39%).

**Baca:** satu kelas tall dengan selector UVH `SUV+MUV` conf ≥0,5 memberi **10/11 benar (91%)**, coverage 55%, dan `h=8,733` (-1,61%). Conf ≥0,6 memberi **9/9 benar (100%)**, coverage 45%, `h=8,741` (-1,52%). SUV saja tidak lebih baik dan anchor-nya lebih sedikit. Semua konfigurasi satu kelas masih di dalam gate 5%.

### 15.4 Konsekuensi

- **Trade-off:** presisi tinggi, coverage turun ke 45–55%. Cawang masih cukup karena ada 9–11 anchor lintas frame; frame t120/t360 bisa kosong, jadi fallback global median tetap perlu.
- **H=1,70** adalah prior pabrikan; H=1,72 memberi `h=8,836` (-0,45%) tetapi itu tuning Cawang. Jangan jadikan default tanpa validasi kamera lain.
- **Tidak ada class-wise median** karena semua anchor satu kelas; cukup robust weighted median.
- **Truk/van/bus tidak masuk** kelas tall; kalau terdeteksi, keluarkan atau fallback.

### 15.5 Rekomendasi

1. **Untuk pipeline produksi yang sederhana dan tahan banting:** pakai **one-class tall**—terima hanya tall car high-confidence, fallback kalau anchor kurang.
2. **Untuk akurasi maksimum:** tetap multi-class + `median within class → median across classes` saat label kelas reliable.
3. **Langkah berikutnya:** latih classifier biner `tall vs not tall` pada 300–500 crop CCTV; UVH `SUV/MUV` high-confidence bisa jadi teacher/pseudo-label. Target presisi ≥95% dan coverage ≥50%.

### 15.6 Berkas

- `scripts/calib_compare/eval_oneclass_tall.py` – evaluasi selector satu kelas dan dampak `h`.
- `out/vehicle_anchor_scan/uvh26_bodyclass/oneclass_tall_summary.json` – ringkasan semua threshold.
- `out/vehicle_anchor_scan/uvh26_bodyclass/uvh26_yolo11x_1920.json` – prediksi dasar.

---

## 16. Validasi SVLD (1 Des 2026)

**Tujuan:** uji apakah formula `h` dan pemilihan satu kelas tall bertahan di SVLD-3D, yang punya GT f, pitch, yaw, dan tinggi kamera.

**Catatan GT:** XML SVLD hanya berisi `f`, `fi` (pitch), `theta` (yaw), `h`. **Tidak ada roll**; model kamera SVLD memakai roll=0. `veh_size` SVLD adalah preset, bukan pengukuran fisik.

### 16.1 Hasil

| Uji | n | Median error | p90 | Lulus <5% |
|---|---:|---:|---:|---:|
| 8 sudut GT + H per objek | 7.350 | **+1,40%** | 4,66% | **91,3%** |
| UrbanOmni keypoint + H per objek | 228 | +13,77% | 27,78% | 16,7% |
| GT corner pada 227 objek yang sama | 227 | +2,21% | 4,79% | 91,2% |

Per scene GT-corner: 0cam +1,00%; 1cam +2,50%; session0_centre +2,42%; session0_right +1,23%; session6_right +3,79%. Semua scene lulus median <5%.

**Efek jarak:** <20 m +11,0%; 20–35 m +6,1%; 35–50 m +3,2%; 50–80 m +1,3%; >80 m +0,6%. Rasio rear-face sederhana bias di jarak dekat; perlu gating atau full projection.

**Persepsi:** UrbanOmni mendeteksi 228/229 mobil, tetapi keypoint-nya tidak akurat. Confidence keypoint tinggi bukan jaminan. Mengganti bottom keypoint dengan bbox bottom hanya menurunkan median ke -9,1%; tetap belum layak.

### 16.2 Putusan

1. **Formula `h` tervalidasi di SVLD** dengan 8 sudut GT; median 1,40%, p90 4,66%, 91,3% lulus.
2. **Bottleneck persepsi:** keypoint UrbanOmni zero-shot hanya 16,7% lulus; GT corner 91,2% pada objek yang sama. Perlu keypoint detector yang lebih baik/fine-tune/anotasi manual.
3. **f tetap bottleneck:** GeoCalib 20/100, AnyCalib 6/100, fusion 17/100; VP + GT f 95/100. Kendaraan tidak bisa menggantikan f.
4. **Vertical VP dari box:** GT boxes 3/5 scene <5% (median absolut ~1,8%); UrbanOmni +36% s/d +318%, belum layak. VP jauh di luar gambar membuat estimasi sangat sensitif terhadap noise keypoint.
5. **Bundle multi-kendaraan:** GT corner 2/5 scene <5%; UrbanOmni 1/5, bias -16% s/d -20%. Bundle bisa menghasilkan `f`, tetapi belum akurat dengan keypoint zero-shot.
6. **Refine median road VP:** v1 corner 11,9 → 17,1 px, h 13,5% → 14,2%; v2 dengan filter + vertical VP GT malah 12,0 → 34,8 px, h 13,6% → 26,2%. Optimasi 2D corner dengan VP jauh tidak stabil; perlu fit 3D box/PnP atau manual.
7. **Mask + cuboid fit:** corner 11,9 → 10,0 px, mask IoU 0,663 → 0,703. Ada perbaikan, tapi belum cukup untuk f/h; siluet hanya mengunci kontur luar.
8. **Roll tidak bisa diuji** di SVLD; jangan klaim roll.
9. **One-class tall tidak berlaku** di SVLD: H median 1,48 m; hanya 3,8% Car ≥1,70 m.

Laporan lengkap: `reports/svld-vehicle-anchor-ordinary/README.md`.

---

## 17. Anchor lebar per kelas (1 Des 2026)

**Ide:** pakai median lebar `W` per kelas sebagai ruler, analog dengan median tinggi `H` per kelas.

**Metode:** lebar muka diambil dari `kp1-kp2` (baris kontak), lalu:

```text
h_W = W_class * (v_ground - v_horizon) / W_px
```

`W_class` = median lebar pabrikan per kelas dari `data/vehicle_dimensions_id.csv`:
MPV 1,730; MPV besar 1,830; SUV 1,735; sedan 1,697; hatchback 1,665 m. Label kombinasi memakai rata-rata prior kelasnya. Agregasi: weighted median, robust MAD 2,5, lalu median dalam kelas → median antar-kelas.

### 17.1 Hasil

| Metode | h (m) | Error vs GT 8,876 |
|---|---:|---:|
| **Tinggi: class-wise median (semua)** | **8,859** | **-0,19%** |
| Tinggi: class-wise robust | 8,814 | -0,70% |
| **Lebar: weighted median** | **8,399** | **-5,37%** |
| Lebar: robust median | 8,304 | -6,44% |
| Lebar: class-wise median | 8,346 | -5,98% |

Per-frame lebar: t0 8,585; t120 7,999; t240 10,368; t360 7,712; t480 8,399; t570 8,260.

### 17.2 Kenapa lebar lebih buruk

- Lebar muka paling sensitif terhadap **yaw/oblique**. Sedikit sisi samping atau spion langsung memperbesar `W_px`, sehingga `h_W` bias rendah.
- Keypoint `kp1-kp2` di model 8-corner tidak selalu tepat di tepi muka; pada beberapa kendaraan, titiknya masuk ke bahu/sisi.
- Sebaran lebar dalam kelas juga besar: MPV 1,655–1,850 m (11,8%), SUV 1,695–1,855 m (9,2%). Median kelas tidak menghilangkan bias armada lokal.
- Filter view frontal/rear tidak memperbaiki: front -7,05%, rear -13,33% (n kecil).

### 17.3 Putusan

1. **Jangan jadikan lebar pengganti tinggi.** Di Cawang, lebar -5,4% s/d -6,4%, sedangkan tinggi -0,2% s/d -0,7%.
2. **Lebar bisa dipakai sebagai cross-check/soft prior**, bukan ruler utama. Kalau dipakai, hanya untuk kendaraan near-frontal dan setelah filter outlier.
3. **Kombinasi tinggi+lebar belum membantu** pada sampel ini; width menurunkan akurasi.
4. Untuk estimasi lebar kendaraan (bukan `h`), pakai `h` dari tinggi lalu hitung `W_meas = W_px * h / (v_ground - v_horizon)`; jangan gunakan `W_class` sebagai hasil pengukuran.

### 17.4 Berkas

- `scripts/calib_compare/cawang_width_anchor.py`
- `out/vehicle_anchor_scan/autocalib_vehicle/width_anchor_summary.json`
- `out/vehicle_anchor_scan/autocalib_vehicle/width_anchor.png`
