"""Transparent Z-score comparison against user-supplied, documented reference tables.
No normative dataset is bundled with NeuroIQ."""
from __future__ import annotations
import csv, io, math
from typing import Any

REQUIRED = {"feature", "age_min", "age_max", "sex", "condition", "montage", "reference", "mean", "sd", "n", "source", "version"}

class NormativeError(ValueError): pass

def parse_normative_csv(raw: bytes) -> list[dict[str, Any]]:
    try: rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    except Exception as exc: raise NormativeError(f"Could not parse CSV: {exc}")
    if not rows: raise NormativeError("CSV contains no data rows.")
    missing = REQUIRED - set(rows[0].keys())
    if missing: raise NormativeError("Missing required columns: " + ", ".join(sorted(missing)))
    clean=[]
    for i, row in enumerate(rows, start=2):
        try:
            item={**row, "age_min":float(row["age_min"]), "age_max":float(row["age_max"]),
                  "mean":float(row["mean"]), "sd":float(row["sd"]), "n":int(row["n"])}
        except Exception: raise NormativeError(f"Invalid numeric field on CSV row {i}.")
        if item["sd"] <= 0 or item["age_min"] < 0 or item["age_max"] < item["age_min"] or item["n"] < 2:
            raise NormativeError(f"Invalid range, SD or sample size on CSV row {i}.")
        if not all(str(item[k]).strip() for k in ["feature","sex","condition","montage","reference","source","version"]):
            raise NormativeError(f"Missing metadata on CSV row {i}.")
        clean.append(item)
    return clean

def compare(value: float, feature: str, age: float, sex: str, condition: str, montage: str, reference: str,
            rows: list[dict[str, Any]]) -> dict[str, Any]:
    matches=[r for r in rows if r["feature"].lower()==feature.lower() and r["age_min"]<=age<=r["age_max"]
             and r["sex"].lower()==sex.lower() and r["condition"].lower()==condition.lower()
             and r["montage"].lower()==montage.lower() and r["reference"].lower()==reference.lower()]
    if len(matches)!=1:
        raise NormativeError("Expected exactly one reference row matching feature, age, sex, condition, montage and reference; found " + str(len(matches)))
    r=matches[0]; z=(float(value)-r["mean"])/r["sd"]
    return {"feature":feature,"observed_value":float(value),"reference_mean":r["mean"],"reference_sd":r["sd"],
            "z_score":round(z,4),"reference_n":r["n"],"reference_source":r["source"],"reference_version":r["version"],
            "matching": {k:r[k] for k in ["age_min","age_max","sex","condition","montage","reference"]},
            "interpretation":"Descriptive standardized difference against the uploaded reference row only; not a diagnosis or universal normality judgment."}
