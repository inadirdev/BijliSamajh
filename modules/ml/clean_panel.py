"""Rebuild the REWD-P hourly panel directly from local minute CSVs."""
from pathlib import Path
import hashlib
import re
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/processed/rewdp"


def hourly(frame):
    times = pd.to_datetime(frame["datetime"], format="mixed", errors="coerce")
    power = pd.to_numeric(frame.iloc[:, 1], errors="coerce")
    valid = power.ge(0) & np.isfinite(power)
    readings = pd.Series(power.where(valid).to_numpy(), index=times).dropna()
    readings = readings[readings.index.notna()]
    by_minute = readings.groupby(readings.index.floor("min")).agg(["min", "max"])
    conflict = by_minute["min"] != by_minute["max"]
    clean = by_minute["min"].mask(conflict)
    hours = clean.resample("h").agg(["mean", "count"])
    hours.columns = ["kw", "minutes"]
    hours.loc[hours.minutes < 45, "kw"] = np.nan
    return hours, dict(invalid=int(len(frame)-len(readings)), repeated=int(len(readings)-len(clean)),
                       conflicts=int(conflict.sum()), usable_minutes=int(clean.count()),
                       retained_minutes=int(hours.loc[hours.kw.notna(),"minutes"].sum()),
                       rejected_hours=int(hours.kw.isna().sum()), hours=int(hours.kw.count()))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    seen, inventory, panels, ids = {}, [], [], set()
    for path in sorted((ROOT/"data/rewdp_sample").glob("*/*.csv")):
        with path.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        city = path.parent.name
        house = int(re.search(r"house(\d+)", path.stem, re.I)[1])
        row = dict(city=city, house=house, file=path.name, sha256=digest)
        inventory.append(row)
        if digest in seen:
            original = seen[digest]
            if house != original["house"] or city != original["city"]:
                raise ValueError("Duplicate contents under different household IDs")
            row.update(duplicate_of=original["file"], rows=original["rows"])
            continue
        if house in ids:
            raise ValueError(f"Conflicting files for household {house}")
        ids.add(house)
        seen[digest] = row
        headers = pd.read_csv(path, nrows=0).columns
        col, = [c for c in headers if re.sub("[^a-z]", "", c.lower()) == "usagekw"]
        frame = pd.read_csv(path, usecols=["datetime", col])[["datetime", col]]
        panel, stats = hourly(frame)
        row.update(rows=len(frame), **stats)
        panels.append(panel.assign(city=city, house=house))
        print(city, house, stats["hours"], flush=True)
    pd.DataFrame(inventory).to_csv(OUT/"audit.csv", index=False)
    pd.concat(panels).rename_axis("time").to_csv(OUT/"hourly.csv", float_format="%.10g")
    print("Files, rows, households:",len(inventory),sum(i["rows"] for i in inventory),len(ids))


if __name__ == "__main__":
    main()
