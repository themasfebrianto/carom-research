# Presentasi: Mendapatkan `f` dari CCTV (SVLD-3D)

**Tanggal:** 29 November 2026  
**Isi:** 8 slide + 1 CSV ringkas + 1 demo PnP sederhana.

## Berkas

| Berkas | Isi |
|---|---|
| `presentasi-f.pptx` | Deck 8 slide |
| `ringkasan-f.csv` | Tabel ringkas semua metode dan hasil |
| `demo_pnp.py` | Demo print `f_est` vs `f_gt` dari hasil PnP tersimpan |
| `make_presentation.py` | Generator deck + chart + CSV |
| `assets/` | Chart PNG yang dipakai di deck |

## Cara pakai

Buka:

```text
reports\presentation-f-2026-11-29\presentasi-f.pptx
```

CSV:

```text
reports\presentation-f-2026-11-29\ringkasan-f.csv
```

Demo (tanpa inference model):

```powershell
py reports\presentation-f-2026-11-29\demo_pnp.py
py reports\presentation-f-2026-11-29\demo_pnp.py --scene 0cam --limit 5
```

Regenerate:

```powershell
py reports\presentation-f-2026-11-29\make_presentation.py
```

Butuh `python-pptx` dan `matplotlib`.

## Angka kunci

- GeoCalib **20/100**; AnyCalib **6/100**.
- VP + `f` GT: **95/100** pose; VP + `f` GeoCalib: **47/100**.
- 3D box PnP GT: **0,0103%** median error `f` (**99,99%**), batas atas.
- 3D box + noise realistis: **1,86%** median, p90 4,30%, **140/150** lulus `<5%`.
- CenterLoc3D epoch 13: vertex 5,5–9,1 px; box 3D belum layak.

## Catatan

- **99,99%** adalah self-consistency box GT, bukan akurasi detektor.
- **1,86%** adalah target jika detektor 3D akurat (dimensi ≤3%, posisi ≤0,3 m, yaw ≤2°, 2D ≤1 px).
- Demo hanya membaca CSV; tidak menjalankan GeoCalib/CenterLoc3D.
