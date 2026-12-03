"""The stated trigger of the IdroGEO landslides of the radar measure (#35).

    uv run --group examples python tools/idrogeo_triggers.py

Reads the IFFI ids of ``benchmarks/measures/radar-2018-2025-landslides.csv``
(set ``idrogeo``), asks IdroGEO once for the causes of every dated IFFI
landslide (:func:`ispra_idrogeo.triggers.triggers`) and writes
``benchmarks/measures/idrogeo-triggers.csv``: the id, the label (``rain``,
``earthquake``, ``works``, ``other``, ``unknown``) and whether rain is the only
trigger. The events of IdroGEO (``eventi:``) carry no cause: they are written
as ``unknown``, so that a fit says how many it left out.

Needs the network; the package never imports ispra-idrogeo.
"""

from __future__ import annotations

import asyncio
import csv
from pathlib import Path

from ispra_idrogeo.client import IdroGEO
from ispra_idrogeo.triggers import triggers

ROOT = Path(__file__).resolve().parent.parent
MEASURES = ROOT / "benchmarks" / "measures"


async def main() -> None:
    with (MEASURES / "radar-2018-2025-landslides.csv").open(encoding="utf-8") as f:
        ids = [r["id"] for r in csv.DictReader(f) if r["set"] == "idrogeo"]
    async with IdroGEO() as client:
        found = await triggers(client)
    out = MEASURES / "idrogeo-triggers.csv"
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "trigger", "rain_only"])
        for uid in ids:
            kind, _, number = uid.partition(":")
            t = found.get(number) if kind == "iffi" else None
            if t is None:
                w.writerow([uid, "unknown", ""])
            else:
                w.writerow([uid, t.label, str(t.rain_only).lower()])
    print(f"{out.relative_to(ROOT)}: {len(ids)} landslides")


if __name__ == "__main__":
    asyncio.run(main())
