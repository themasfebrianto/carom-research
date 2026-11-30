import json
import statistics
from pathlib import Path

p = Path(r"D:\Kerjaan\riset-carom\out\vehicle_anchor_scan\autocalib_vehicle\bodyclass_anchor_summary.json")
d = json.loads(p.read_text(encoding="utf-8"))
rows = d["rows"]
GT = d["reference_h_m"]
print("GT", GT)

groups = {}
for r in rows:
    groups.setdefault(r["class"], []).append(r)

print(f"{'class':22s} {'n':>2s} {'mean':>6s} {'median':>6s} {'min':>6s} {'max':>6s}")
for cls, rs in groups.items():
    hs = [r["h_m"] for r in rs]
    print(f"{cls:22s} {len(hs):2d} {statistics.mean(hs):6.3f} "
          f"{statistics.median(hs):6.3f} {min(hs):6.3f} {max(hs):6.3f}")

class_means = [statistics.mean([r["h_m"] for r in rs]) for rs in groups.values()]
class_medians = [statistics.median([r["h_m"] for r in rs]) for rs in groups.values()]
counts = [len(rs) for rs in groups.values()]

print()
print("equal-weight mean of class means", round(statistics.mean(class_means), 3),
      "err", round(100 * (statistics.mean(class_means) - GT) / GT, 2))
print("count-weight mean of class means",
      round(sum(m * c for m, c in zip(class_means, counts)) / sum(counts), 3))
print("median of class medians", round(statistics.median(class_medians), 3),
      "err", round(100 * (statistics.median(class_medians) - GT) / GT, 2))
print("equal-weight mean of class medians",
      round(statistics.mean(class_medians), 3),
      "err", round(100 * (statistics.mean(class_medians) - GT) / GT, 2))

kept = [r for r in rows if r["robust_keep"]]
groups2 = {}
for r in kept:
    groups2.setdefault(r["class"], []).append(r)
print()
print("After global robust filter")
for cls, rs in groups2.items():
    hs = [r["h_m"] for r in rs]
    print(f"{cls:22s} {len(hs):2d} mean {statistics.mean(hs):6.3f} "
          f"median {statistics.median(hs):6.3f}")

cm2 = [statistics.mean([r["h_m"] for r in rs]) for rs in groups2.values()]
cmed2 = [statistics.median([r["h_m"] for r in rs]) for rs in groups2.values()]
print("equal-weight mean of class means", round(statistics.mean(cm2), 3),
      "err", round(100 * (statistics.mean(cm2) - GT) / GT, 2))
print("median of class medians", round(statistics.median(cmed2), 3),
      "err", round(100 * (statistics.median(cmed2) - GT) / GT, 2))
