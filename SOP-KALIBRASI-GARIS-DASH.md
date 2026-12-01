# SOP Kalibrasi & Klasifikasi Kamera dari Garis Dash Jalan

**Tujuan:** mengklasifikasikan kamera berdasarkan marka yang tersedia, lalu menentukan apa yang **masih bisa** didapat — bukan menolak kamera hanya karena di bawah konfigurasi ideal.

**Keluaran:** grade A–E per kamera, parameter yang bisa diestimasi (`f`, pose, `h`, homografi), ketidakpastian, dan langkah upgrade.

**Prinsip:** **klasifikasikan dulu, jangan tolak.** "Minimum" hanya syarat untuk Grade A/B. Kamera dengan satu garis dash tetap dapat Grade C/D dan informasi yang berguna; hanya Grade E yang tidak bisa dikalibrasi dari garis.

---

## 0. Ringkasan grade

| Grade | Konfigurasi | Anchor | Yang didapat | Pemakaian |
|---|---|---|---|---|
| **A** | ≥3 garis; ≥5 dash/garis dash; ≥20 titik solid | `W` + `P` + `D`; cek independen | `f`, pose, `h`, homografi **metrik** | kandidat pengukuran/metrologi |
| **B** | 2 garis (1 dash + 1 solid, atau 2 dash berjarak `W`); ≥3 dash/garis; ≥10 solid **atau** ≥3 dash pada garis kedua | `W` + `P` + `D` | `f`, pose, `h`, homografi **metrik**; redundansi rendah | pengukuran/screening; validasi wajib |
| **C** | 1 garis dash + `h` diketahui + `P/D`; atau 3 garis sejajar + `W`; atau 2 garis dengan `W/P` belum pasti | salah satu anchor alternatif | `f`/pose **kondisional**; homografi relatif/terbatas | screening, estimasi awal; validasi ketat |
| **D** | 1 garis dash tanpa `h/W/P`; atau garis ada tetapi tidak ada anchor metrik | tidak ada | VP/pose/relatif saja; **`f` absolut tidak teridentifikasi** | visualisasi, geometri lajur, skala relatif |
| **E** | tidak ada garis layak; jalan melengkung; PTZ/oklusi berat | — | tidak ada | tandai untuk datasheet/lapangan/GeoCalib |

**Baca:** Grade C dan D **bukan kegagalan**. Keduanya tetap masuk inventaris Bina Marga dan punya jalur upgrade.

---

## 1. Model dan degenerasi

Model: kamera lubang jarum, principal point di tengah, roll = 0 (atau dimodelkan), jalan datar/lurus.

Parameter yang dicari:

```text
f, pitch, yaw, h, Xp, Y0
```

- `Xp` = fase longitudinal pola dash
- `Y0` = offset lateral garis dash
- `W` = lebar lajur (m)
- `P` = periode dash (m)
- `D` = panjang dash (m)

**Yang diketahui:** `W`, `P`, `D` (standar/ukur). **Yang dioptimasi:** 6 parameter di atas.

### 1.1 Degenerasi

Tanpa anchor lateral, `f`, `h`, dan skala jalan tidak terpisah. Satu garis dash saja **tidak memberi `f` absolut**:

- BELMERA dash-only: `f=1101,09`, RMS `0,320 px`; memaku `f=989,11` juga memberi RMS `0,320 px`. Kurva `f` datar.
- Menambah garis solid satu lebar lajur: BELMERA `f=811,55`, RMS `0,439 px`; memaku `f=989,11` menaikkan RMS ke `1,674 px`.

**Implikasi klasifikasi:**

- Satu garis dash + tidak ada anchor → **Grade D** (pose/relatif).
- Satu garis dash + `h` diketahui + `P/D` → **Grade C** (secara geometri `h` menggantikan anchor lateral; belum diuji di repo, wajib validasi).
- Satu garis dash + lebar cat diketahui (`0,15 m`) + `P/D` → **Grade C** (anchor lateral kecil; sensitif).
- Dua garis berjarak `W` + `P/D` → **Grade B**.
- Tiga garis sejajar + `W` (tanpa `P/D`) → **Grade C** (cross-check; assignment garis rawan).
- Tiga garis + `W` + `P/D` + semua gerbang → **Grade A**.

---

## 2. Anchor: kunci klasifikasi

Kamera dinilai dari **anchor yang tersedia**, bukan hanya jumlah garis.

| Anchor | Memberi | Cara mendapat |
|---|---|---|
| `W` lebar lajur | skala lateral | 2 garis; ukur; kontainer 20 ft; kendaraan known |
| `P/D` periode/panjang dash | skala longitudinal | standar kelas jalan; ukur marka |
| `h` tinggi kamera | skala vertikal/lateral | survei; gambar instalasi; laser |
| lebar cat | skala lateral kecil | standar 0,15 m; sensitivity tinggi |
| 3 garis sejajar + `W` | `f/h` tanpa `P/D` | 3 garis berjarak sama |
| objek known | cek independen | kontainer 20 ft; kendaraan datasheet |

**Aturan anchor:**

- Untuk `f` absolut, butuh **minimal satu anchor lateral + satu anchor longitudinal**.
- `W` + `P/D` adalah kombinasi utama (Grade A/B).
- `h` + `P/D` adalah alternatif untuk satu garis (Grade C).
- 3 garis sejajar + `W` memberi keduanya lewat spasi garis (Grade C/B).
- Tanpa anchor: hanya pose/relatif (Grade D).
- Semua anchor harus **diukur/standar**, bukan ditebak agar `f` cocok.

---

## 3. Klasifikasi A–E

### 3.1 Grade A — metrik penuh

| Syarat | Nilai |
|---|---|
| Garis | ≥3 garis: 2 dash + 1 solid (3 lajur) atau 2 dash + 2 solid |
| Dash | ≥5 dash per garis dash |
| Solid | ≥20 titik tersebar |
| Anchor | `W`, `P`, `D` diketahui/terukur |
| Jalan | lurus/datar; tidak ada merge/exit |
| Kamera | statis; pitch 2–30°; roll <2° |
| Fit | RMS ≤3 px; DoF ≥13; `f` sigma ≤3% |
| Stabilitas | sebaran `f` 3–5 frame ≤5% |
| Cek independen | kontainer/kendaraan/datasheet ≤5–10% |

**Output:** `f`, pose, `h`, homografi metrik; kandidat pengukuran L/W/H.
**Status:** A — layak penuh (masih perlu sertifikasi untuk metrologi legal).

### 3.2 Grade B — metrik dengan redundansi rendah

| Syarat | Nilai |
|---|---|
| Garis | **2 garis**: 1 dash + 1 solid, atau 2 dash berjarak `W` |
| Dash | ≥3 dash pada garis utama; jika garis kedua dash, ≥3 dash juga |
| Solid | ≥10 titik tersebar **jika garis kedua solid**; tidak perlu jika garis kedua dash |
| Anchor | `W`, `P`, `D` diketahui/terukur |
| Jalan/kamera | sama dengan A |
| Fit | RMS ≤3 px; DoF ≥13; `f` sigma ≤3% |
| Cek independen | disarankan; jika tidak ada → **B− (bersyarat)** |

**Output:** `f`, pose, `h`, homografi metrik; error `f` tipikal 2–3% pada data SVLD.
**Status:** B — layak untuk pengukuran/screening; validasi wajib.
**B−:** B tanpa cek independen; error bisa sistematis, status bersyarat (bukan C).

**Dua garis dash:** garis kedua memberi anchor lateral; 3 dash/garis sudah cukup, tidak perlu 10 titik solid. Contoh: Pluit `f=1003,87`, RMS 0,487 px, 2 garis × 3 dash, `W=3,6 m` (belum diukur).

**Contoh tervalidasi:** SVLD `session0_right` (5 dash + solid): `f` −2,52%; `session6_right` (4 dash + solid): −1,92%; Cawang (dash + solid): `f=1082,58`, kontainer 20 ft −0,2%.

### 3.3 Grade C — kondisional / relatif

Grade C adalah **menu alternatif**, bukan satu syarat kaku. Pilih salah satu:

| Jalur C | Syarat | Yang didapat | Batas |
|---|---|---|---|
| **C1. Satu garis dash + `h` + `P/D`** | `h` disurvei; `P/D` diketahui; ≥3 dash | `f`, pose, skala dari `h` | belum diuji repo; wajib validasi objek known |
| **C2. Satu garis dash + lebar cat + `P/D`** | lebar cat 0,15 m; ≥4 dash | `f`, pose | sensitif; error lateral besar |
| **C3. Tiga garis sejajar + `W`** | 3 garis berjarak sama; `W` diketahui | `f`, `h`, pose | assignment garis rawan; 0/45 di SVLD otomatis |
| **C4. Dua garis + `W` tetapi `P/D` belum pasti** | `W` diketahui; `P/D` diuji beberapa nilai | `f` relatif/interval | bukan metrik sampai `P/D` dipastikan |

**Output C:** pose/`f` kondisional; homografi relatif atau metrik terbatas.
**Status:** C — screening/estimasi awal; jangan untuk metrologi tanpa upgrade + validasi.

**Catatan:** dua garis + `W/P/D` tetapi tanpa cek independen bukan C, melainkan **B−** (lihat §3.2).

### 3.4 Grade D — pose/relatif saja

| Kondisi | Yang didapat |
|---|---|
| 1 garis dash, tanpa `h/W/P` | road VP; pitch/yaw (dengan prior `f`); homografi proyektif up to scale |
| Garis ada tetapi tidak ada anchor metrik | geometri lajur; jarak relatif; bukan `f` absolut |
| 2 garis tetapi `W` tidak diketahui | pose/relatif; `f` tidak terpisah |

**Output D:** VP/pose, relative scale; **tidak ada `f` absolut**.
**Status:** D — visualisasi/geometri; bukan pengukuran.

### 3.5 Grade E — tidak bisa dari garis

- Tidak ada garis dash/solid yang terlihat.
- Jalan melengkung tajam/crest/sag dalam seluruh frame.
- Kamera PTZ/bergerak; zoom berubah.
- Oklusi berat, malam tanpa marka, resolusi terlalu rendah.

**Output:** tidak ada dari garis; gunakan datasheet kamera, GeoCalib (pitch/roll saja), survei lapangan, atau kontainer.

**Status:** E — tandai untuk kalibrasi lapangan/datasheet.

---

## 4. Jumlah observasi dan DoF per grade

Model `fit_dash_line.mjs`:

- 1 dash = 3 observasi: `yFar`, `yNear`, `u`.
- 1 titik solid = 1 observasi.
- 6 parameter.
- **DoF = 3n + m − 6**.

| Grade | Garis | n dash | m solid | DoF | Status |
|---|---|---:|---:|---:|---|
| **A** | ≥3 | ≥5/garis | ≥20 | ≥44 | penuh |
| **B** | 2 | ≥3 | ≥10 **atau** ≥3 dash di garis kedua | ≥13 | layak |
| **C1** | 1 | ≥3 | 0 | ≥3 | kondisional |
| **C3** | 3 | 10 titik/garis | — | ≥24 | cross-check |
| **D** | 1 | — | — | tidak berlaku | pose saja |

**Aturan jumlah:**

- Grade A/B: **≥3 dash/garis** (minimum), **≥5** (disarankan); **≥10 titik solid** jika garis kedua solid, atau **≥3 dash** jika garis kedua juga dash.
- Grade C1/C2: **≥3–4 dash**; tidak perlu solid; validasi eksternal wajib.
- Grade C3: **3 garis**, ≥10 titik/garis.
- Grade D: tidak ada syarat DoF; hanya pose.
- Jangan memakai dash yang terpotong kendaraan/tepi citra.

---

## 5. Kelayakan lokasi (per grade)

| Syarat | A/B | C | D |
|---|---|---|---|
| Jalan lurus/datar | wajib; deviasi ≤2 px | segmen pendek boleh | boleh, pose saja |
| Lebar lajur konstan | wajib | sebaiknya | tidak wajib |
| Solid tepat satu `W` | wajib (atau 2 dash `W`) | boleh alternatif | tidak ada |
| Tidak ada merge/exit | wajib | hindari | — |
| Tidak ada crosswalk/stop/gore | wajib | hindari | — |
| Kamera statis | wajib | wajib | wajib |
| Oklusi | minimal | sedang | boleh |

**Bukan hard reject:** jalan melengkung → turun ke C dengan segmen pendek, atau D; bukan E otomatis. Kamera dengan satu garis → D, bukan E; masih ada pose/VP.

---

## 6. Kelayakan kamera dan citra

| Parameter | A/B | C | D |
|---|---|---|---|
| Statis | wajib | wajib | wajib |
| Resolusi | native ≥1280×720 | ≥1280×720 | ≥720p |
| Pitch | 2–30° | 2–30° | 2–40° |
| Roll | <2° | <2° | <5° |
| hFOV | 19–62° | 19–62° | — |
| Dash terdekat | ≥40 px | ≥30 px | — |
| Dash terjauh | ≥10 px | ≥8 px | — |
| Median temporal | 20–50 frame | 20–50 frame | 10–30 frame |
| Distorsi | terkoreksi | terkoreksi | toleran |

**Aturan:** `f` selalu dilaporkan pada lebar citra tertentu; jangan bandingkan `f` antar-resolusi. PTZ/zoom berubah = tidak berlaku untuk semua grade.

---

## 7. Standar marka — anchor metrik

`W`, `P`, `D` wajib untuk A/B. Untuk C, gunakan anchor alternatif (`h`, lebar cat, 3 garis). Jangan menyesuaikan nilai agar `f` cocok.

| Lokasi/kelas | `W` | `P` | `D` | Bukti |
|---|---:|---:|---:|---|
| BrnoCompSpeed/SVLD highway (A–C) | 3,5 m | 9 m | 1,5 m (dash yang dipakai; marka panjang 3 m juga ada) | tervalidasi: `f` −2,52% / −1,92% |
| Cawang (tol, Indonesia) | 3,60 m | 13 m | 5 m | `f=1082,58`; kontainer 20 ft −0,2% |
| BELMERA | 3,6 m (asumsi) | 13 m | 5 m | `f=811,55` |
| Urban China (0cam/1cam) | 3,0–3,5 m | 6/10/15 m | 2/3/4 m | belum diuji; jangan pakai standar highway |
| Lokasi baru | **ukur** | **ukur/standar kelas** | **ukur/standar kelas** | tanpa ini: C/D |

**Cara mendapat anchor:**

1. **Ukur `W`** dengan meteran/laser, satelit, kontainer 20 ft, atau kendaraan known.
2. **Ukur `P`/`D`** dari marka atau standar kelas jalan.
3. **Ukur `h`** untuk jalur C1: laser dari permukaan jalan ke lensa; gambar instalasi; RTK.
4. **Jangan** pakai `W=3,6 m` universal; SVLD 3,0–3,67 m; Cawang 3,6 m lokal.
5. **Jangan** campur `P=13 m` (tol) dengan `P=8/9 m` (kota) — rasio 1,6× menggeser `f`.

---

## 8. Anotasi per grade

| Elemen | A | B | C | D |
|---|---|---|---|---|
| Centerline dash | wajib | wajib | wajib | garis saja |
| Ujung dash | ≥5/garis | ≥3/garis | ≥3 | — |
| Titik solid | ≥20 | ≥10 | — | — |
| Garis sejajar | 3–4 | 2 | 1–3 | 1 |
| Akurasi ujung dash | ≤2 px | ≤2 px | ≤3 px | — |
| Akurasi solid | ≤1 px | ≤1 px | — | — |

**Yang tidak boleh:** tepi cat (bias setengah lebar), gap sebagai dash, guardrail/curb/bahu/median sebagai solid, garis lawan arah, dash terpotong.

**Simpan:** `width`, `height`, `W`, `P`, `D`, `lane`, `row`, `grade`, `missing`.

---

## 9. Fit dan gerbang per grade

### 9.1 Prosedur

1. Median temporal 20–50 frame.
2. Pilih segmen; hitung garis/dash/solid; tentukan grade awal.
3. Anotasi; jangan ubah `W/P/D` untuk mengejar `f`.
4. Fit `f` bebas; cek `scan-f` (minimum jelas).
5. Sensitivitas `W/P/D`; multi-frame; cek known.
6. Tetapkan grade final + status.

### 9.2 Gerbang

| Gerbang | A | B | C | D |
|---|---|---|---|---|
| DoF | ≥44 | ≥13 | ≥3 | — |
| RMS | ≤3 px | ≤3 px | ≤4 px | — |
| `f` sigma | ≤3% | ≤3% | ≤5% | — |
| `W` ±0,1 m | Δ`f` ≤5% | ≤5% | ≤10% | — |
| `P` ±0,2 m | Δ`f` ≤5% | ≤5% | ≤10% | — |
| `f` antar-frame | ≤5% | ≤5% | ≤10% | — |
| Cek known | ≤5% | ≤10% | ≤15% | — |
| Jalan lurus | ≤2 px | ≤2 px | ≤3 px | — |
| Status | A | B/B− | C | D |

**Catatan RMS:** `SOP-KALIBRASI-CCTV.md` menuntut RMS <2 px untuk data bersih. Untuk dash fit pada citra tele/kontras rendah, 2–4 px masih bisa B/C bila cek known dan multi-frame lulus; >5 px = C/D, bukan A/B.

**Aturan penting:** RMS kecil bukan jaminan `f` benar. IoU/siluet hanya mengunci `f·h`, bukan `f` dan `h`. Jangan memilih `f` dari IoU.

---

## 10. Homografi per grade

| Grade | Homografi | Skala | Valid untuk |
|---|---|---|---|
| A | metrik | `W/P/D` + known check | pengukuran L/W/H |
| B | metrik | `W/P/D` | pengukuran/screening |
| C | relatif/terbatas | `h`/lebar cat/3 garis | screening, estimasi awal |
| D | proyektif/pose | tidak ada | visualisasi/geometri |
| E | — | — | — |

**Konstruksi (Mode A):**

```text
K = [[f, 0, cx], [0, f, cy], [0, 0, 1]]
R = rotasi kamera terhadap jalan (pitch, yaw, roll)
t = -R * [0, 0, h]^T
H = K * [r1, r2, t]
```

**Validitas:**

- Hanya untuk bidang jalan (Z=0) dan segmen lurus/datar yang dikalibrasi.
- Rentang longitudinal valid (X pada model `fit_dash_line`) = dari dash terdekat ke terjauh; jangan ekstrapolasi >1,5×.
- Ketidakpastian kedalaman naik sebagai `Z²/(f h) σ_px`.
- Untuk tinggi objek, gunakan model kamera penuh, bukan homografi bidang.

**Homografi langsung (Mode B, tanpa `f`):**

- 4 titik dengan koordinat dunia diketahui; tidak ada tiga yang segaris.
- Valid hanya di dalam segi empat; tidak bisa mengukur tinggi.
- Garis dash + solid + `P` bisa memberi 4 titik hanya jika stasiun transversal diketahui; jika tidak, gunakan Mode A.

---

## 11. Klasifikasi CCTV Bina Marga

### 11.1 Lembar klasifikasi per kamera

| Field | Isi |
|---|---|
| Camera ID / KM | |
| Resolusi / stream | |
| Statis? | ya/tidak |
| Jalan lurus/datar? | ya/tidak |
| Garis terlihat | 0/1/2/3+; dash/solid |
| Jumlah dash | |
| Titik solid | |
| `W` | nilai + sumber (ukur/kontainer/standar) |
| `P` / `D` | nilai + sumber |
| `h` | nilai + sumber (survei/gambar) |
| Anchor lengkap? | ya/tidak; mana yang kurang |
| Grade awal | A/B/C/D/E |
| Missing | |
| Upgrade | |

Template CSV: `reports/cctv-bina-marga-classification-template.csv` (header + contoh Cawang).

### 11.2 Aturan grading cepat

```text
3+ garis, W/P/D ada, ≥5 dash, ≥20 solid, semua gerbang  -> A
2 garis, W/P/D ada, ≥3 dash/garis (≥10 solid atau 3 dash kedua), gerbang -> B (B- tanpa cek known)
1 garis + h + P/D                                       -> C1
1 garis + lebar cat + P/D                               -> C2
3 garis sejajar + W                                     -> C3
2 garis + W, P/D belum pasti                            -> C4
2 garis + W/P/D, tanpa cek known                        -> B−
1 garis tanpa h/W/P                                     -> D
tidak ada garis / PTZ / melengkung tajam                -> E (curve ringan -> D/C segmen pendek)
```

### 11.3 Jalur upgrade

| Dari | Ke | Tindakan |
|---|---|---|
| D | C1 | ukur `h` dari gambar instalasi/laser; `P/D` dari standar |
| D | C3 | cari 3 garis sejajar; ukur `W` |
| C1/C2/C3 | B | tambah garis kedua berjarak `W`; ukur `W/P/D`; cek known |
| B− | B | tambah cek independen (kontainer/kendaraan/datasheet) |
| B | A | tambah garis/dash/solid; multi-frame; semua gerbang |
| E | C/D | pindah ke segmen lurus; pilih frame dengan marka; datasheet/lapangan |

**Contoh Bina Marga:**

- **Cawang KM 00+500**: 2 dash + solid, `W=3,60`, `P=13`, `D=5`, kontainer 20 ft → **B/A** (tergantung jumlah dash/cek).
- **Kamera dengan 1 dash + tinggi tiang diketahui**: → **C1**; bisa memberi `f`/pose kondisional; upgrade ke B dengan mencari solid/container.
- **Kamera dengan 2 dash + `W` dari satelit, `P` belum pasti**: → **C4**; uji `P=6/10/15` dan pilih yang konsisten; jangan klaim metrik sampai `P` dipastikan.
- **Kamera melengkung/PTZ**: → **E**; jangan paksakan dash; gunakan datasheet/lapangan.

---

## 12. Pohon keputusan (output grade)

```text
Kamera statis? ── tidak ──> E (PTZ/bergerak)
   │ ya
Ada garis dash terlihat? ── tidak ──> E (tidak ada marka)
   │ ya
Jalan lurus/datar cukup? ── tidak ──> D (pose) / cari segmen pendek → C
   │ ya
Berapa garis & anchor?
   ├─ ≥3 garis + W/P/D + dash/solid cukup -> A (uji gerbang)
   ├─ 2 garis + W/P/D + dash/solid cukup  -> B (B- tanpa cek)
   ├─ 1 garis + h + P/D                   -> C1
   ├─ 1 garis + lebar cat + P/D           -> C2
   ├─ 3 garis sejajar + W                 -> C3
   ├─ 2 garis + W, P/D belum pasti        -> C4
   └─ 1 garis tanpa anchor                -> D
   │
Uji fit + gerbang; jika gagal turun grade, bukan E otomatis
```

---

## 13. Jebakan

1. **Menganggap "minimum" sebagai hard reject** — kamera dengan 1 garis tetap D/C, bukan E.
2. **Satu garis dash tanpa anchor** — `f` datar (BELMERA); jangan klaim `f`.
3. **Dash 3 m vs 1,5 m** — SVLD highway 1,5 m; asumsi 3 m memberi `f` +19,2%.
4. **`W=3,6 m` universal** — salah; ukur per lokasi.
5. **`P=13` vs `8/9`** — rasio 1,6×; `f` bergeser.
6. **Guardrail/curb/bahu/median sebagai solid** — bukan batas lajur; offset bukan `W`.
7. **Jalan melengkung** — model garis lurus gagal; turun C/D, bukan paksa A/B.
8. **Dash terpotong** — ujung palsu; RMS bagus, `f` bias.
9. **Resolusi berubah** — `f` px berubah; sebut lebar citra.
10. **PTZ/zoom berubah** — semua grade batal.
11. **IoU/siluet untuk memilih `f`** — hanya `f·h`; bukan `f` absolut.
12. **Menyesuaikan `W/P` agar `f` cocok** — sirkular.
13. **Ekstrapolasi homografi** — error depth kuadratik.

---

## 14. Template pelaporan

```text
Lokasi / Camera ID:
Tanggal:
Resolusi / stream:
Statis: ya/tidak
Jalan: lurus/datar; segmen Y ...–... m

Marka:
  garis: ... dash + ... solid
  dash: ... ; solid points: ...
  W = ... m (sumber)
  P = ... m (sumber)
  D = ... m (sumber)
  h = ... m (sumber, untuk C1)

Fit:
  f = ... px; pitch = ...°; yaw = ...°; h = ... m
  RMS = ... px; DoF = ...; sigma f = ...%
  sensitivitas W/P/D: ...%
  sebaran f antar-frame: ...%
  cek known: ...%

Grade: A / B / B− / C1 / C2 / C3 / C4 / C5 / D / E
Missing:
Upgrade:
Rentang valid homografi: ...–... m
```

---

## 15. Ringkasan satu baris

**Klasifikasikan dulu, jangan tolak.** Grade A/B butuh 2–3 garis + `W/P/D`; Grade C memakai anchor alternatif (`h`, lebar cat, 3 garis); Grade D tetap memberi pose/relatif; hanya Grade E yang tidak bisa dari garis.
