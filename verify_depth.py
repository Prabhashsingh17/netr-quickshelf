"""Compute the contiguous rank depth independently from the submitted CSV."""
import csv
from pathlib import Path
from collections import Counter, defaultdict
import sys

def build():
    root = Path(__file__).resolve().parent
    groups = defaultdict(Counter)
    with (root / "zepto_submission.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row["locality"], row["keyword"]
            groups[key][int(row["position"])] += 1
    output = [["locality","keyword","rows","last_contiguous_rank","first_unobserved_rank",
               "gaps_inside_observed_range","yoga_bar_top_20"]]
    with (root / "zepto_submission.csv").open(encoding="utf-8-sig", newline="") as f:
        yoga = Counter((r["locality"],r["keyword"]) for r in csv.DictReader(f)
                       if int(r["position"]) <= 20 and r["brand"] == "Yoga Bar")
    for key, counts in sorted(groups.items()):
        if min(counts) < 1 or max(counts.values()) != 1:
            raise ValueError(f"Invalid or duplicate rank in {key}")
        first = 1
        while first in counts:
            first += 1
        output.append([*key,len(counts),first-1,first,max(counts)-len(counts),yoga[key]])
    return output

if __name__ == "__main__":
    csv.writer(sys.stdout,lineterminator="\n").writerows(build())
