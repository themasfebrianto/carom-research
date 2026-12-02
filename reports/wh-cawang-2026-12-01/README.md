# Cawang: W/H yang Akurat dan Reproducible (L Di-skip)

**Tanggal:** 2 Desember 2026  
**Fokus:** lebar (W) dan tinggi (H) saja; panjang (L) tidak diukur.  
**Kamera:** dash fit Cawang `f=1082,58`, pitch `2,432°`, yaw `0,271°`, `h=8,876 m`.

---

## 1. Ringkasan

| Kasus | W | H | Error | Spread (seed) | Status |
|---|---:|---:|---:|---:|---|
| **20 ft container**, L & Z0 dipaku | **2,457 m** | **2,590 m** | **+0,78% / −0,02%** | 1,3 cm / 0,7 cm | **lulus** |
| **Mobil Cawang**, W dipaku 1,73 | 1,730 | **1,697 m** | — / **+0,11%** | — / 7,1 cm | **lulus H** |
| **Mobil Cawang**, H dipaku 1,695 | **1,865 m** | 1,695 | **overall W** | 0,4 cm | **body W belum** |
| **SUV rear** (laporan lama) | **2,041 m** | 1,835 | **overall W** | — | body W belum |

1. **Container W/H akurat dan stabil.** Dengan L ISO 6,058 m dan tinggi alas 1,772 m dipaku, W/H keluar <1% pada 5 seed; spread 1,3 cm dan 0,7 cm.
2. **H mobil akurat.** Dengan W body 1,73 m dipaku, H 1,697 m (+0,11%), spread 7,1 cm.
3. **W mobil 1,865 m adalah overall width, bukan body width.** Body Avanza/BR-V/Mobilio ~1,73 m; spion menambah ~0,13–0,15 m. Mobil 1,865 m dan SUV 2,041 m konsisten dengan **overall width termasuk spion**.
4. **W container tidak punya masalah definisi:** tidak ada spion, jadi body dan overall sama; 2,457 m vs ISO 2,438 m (+0,78%).
5. **Reproducibility:** parameter pengganggu harus dipaku — L dan Z0 untuk container; W untuk H mobil. Tanpa itu, single-frame W/H ambigu.

---

## 2. Metode

- Mask: container-only 20 ft (`gsam2_20ft/container_mask_0.npy`) dan mobil Cawang t=0 (`cawang_t0_car0_mask.npy`).
- Fit box: `(X, Y, yaw, W, H)` dengan IoU siluet.
- Container: L=6,058; Z0=1,772; 5 seed.
- Mobil H: W=1,73; L bebas; 3 seed.
- Mobil W: H=1,695; L bebas; 3 seed.
- Semua memakai seed tetap dan `differential_evolution` + polish.

---

## 3. Hasil validasi

Dari `out/wh_validate/wh_validate.csv`:

```text
case                             W med   W err   H med   H err  spread W/H    IoU pass
20ft_container_L_Z0_fixed        2.457   +0.78%   2.590   -0.02% 0.013/0.007  0.973 True (W+H)
car_W_fixed_1.73                 1.730   +0.00%   1.697   +0.11% 0.000/0.071  0.915 True (H)
car_H_fixed_1.695                1.865   +7.81%   1.695   +0.00% 0.004/0.000  0.919 False (W)
```

**Bacaan:**

- Container: W/H **<1%**, spread <1,5 cm. Ini hasil yang reproducible.
- Mobil H: **+0,11%**, spread 7,1 cm. Bagus untuk screening.
- Mobil W: 1,865 m vs body 1,73 m (+7,8%). Ini bukan error acak: lebar yang diukur adalah **overall width termasuk spion**. Untuk body width, spion harus dibuang dari mask atau diukur terpisah.
- SUV rear 2,041 m vs body 1,85 m (+10,3%) menunjukkan pola yang sama: yang terukur adalah overall width.

---

## 4. Definisi W yang harus dipilih

| Definisi | Nilai mobil | Alat |
|---|---:|---|
| Track width | ~1,50–1,60 m | pusat ban |
| **Body width** | **~1,73 m** | sisi bodi, tanpa spion |
| **Overall width** | **~1,86–1,90 m** | termasuk spion |
| Container width | 2,438 m | ISO, tanpa spion |

Regulasi Indonesia (PP 55/2012) memakai **body width**. Jadi angka 1,865 m belum boleh dipakai sebagai body width; ia adalah overall width. Untuk ODOL, laporkan keduanya dan gunakan body width untuk ambang 2,50 m.

---

## 5. Reproduksi

```powershell
& "C:\Users\omega\AppData\Local\Temp\opencode\geoenv\Scripts\python.exe" `
  scripts\wh_validate.py
```

Output:
- `out/wh_validate/wh_validate.json`
- `out/wh_validate/wh_validate.csv`

Skrip memakai seed tetap (`0..4` container, `0..2` mobil), sehingga hasilnya deterministik pada mesin/environment yang sama.

---

## 6. Batas dan langkah berikutnya

1. **Container** hanya satu jenis (20 ft TEMA). Perlu 40 ft dan 45 ft; L/Z0 harus diketahui.
2. **Mobil** hanya satu instance (Cawang t=0, model belum pasti Avanza/BR-V/Mobilio).
3. **W body mobil** belum terukur; perlu mirror exclusion/face-specific W.
4. **ODOL W/H tanpa anchor:** kalau W dan H sama-sama tidak diketahui, single-frame masih ambigu. Perlu kontak tanah atau multi-frame.
5. **H** sudah siap; pertahankan rusuk vertikal/kontak tanah dan tambah multi-frame.
6. **W truk/kontainer** sudah di jalur yang benar; fokus berikutnya adalah mirror exclusion untuk body W mobil, atau validasi container 40 ft.

---

## 7. Artefak

| Berkas | Isi |
|---|---|
| `scripts/wh_validate.py` | Validasi W/H reproducible |
| `out/wh_validate/wh_validate.json` | Hasil per seed |
| `out/wh_validate/wh_validate.csv` | Ringkasan tabel |
| `out/envelope-run/container_z0_fixed_test.py` | Uji container L/Z0 fixed |
| `out/urbanomni-test/car_mask_wh_test.py` | Uji mobil W/H |
| `out/urbanomni-test/car_wh_fit.png` | Overlay H-fixed vs W-fixed |
| `out/urbanomni-test/car_width_profile.py` | Profil W di bidang muka |

---

## 8. Scope final: W/H saja (L tidak diukur)

Redaksi menyetujui fokus **W dan H**; **L tidak diukur**. Konsekuensinya:

- **H** tidak butuh L. Ukur dari kontak tanah ke titik tertinggi.
- **W** tidak butuh L **hanya pada pandangan depan/belakang (face view)**.
- **W pada 3/4** tetap butuh L sebagai anchor; kalau L tidak dipakai, frame 3/4 harus ditolak.
- Untuk truk/OD, target ukur adalah **cargo/container**, bukan kabin; spion harus dikeluarkan dari mask.

### Status W/H untuk OD

| Jenis | W | H | Status |
|---|---|---|---|
| Container 20 ft | +0,78% | −0,02% | **validated**, 5 seed |
| Container 40 ft / high cube | metode sama | tergantung standar/high cube | perlu validasi |
| Truk box | face view + mirror-free | atap harus terlihat | perlu 10–20 GT |
| OD cargo overhang | direct extent | direct extent | perlu mask/GT |

### Klaim aman

> “Untuk container/truk box, W dan H terukur dari satu frame face view dengan akurasi <1–2% pada container 20 ft. Untuk OD umum, W/H dapat diukur dengan syarat bentuk cargo kotak, spion dikeluarkan, dan top terlihat; L tidak diukur.”

### Langkah berikutnya

1. Validasi W/H container **40 ft / high cube** (L tidak perlu untuk face view).
2. Kumpulkan 10–20 truk box/OD dengan W/H diketahui.
3. Pisahkan body/cargo dari spion pada truk.
4. Terapkan gate face view untuk W; H boleh dari view mana pun asal top terlihat.
5. Setelah itu baru klaim ODOL W/H untuk screening; penegakan hukum tetap butuh validasi tambahan.
