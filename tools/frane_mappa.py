"""The landslides of the bench's map: IdroGEO dated landslides with the radar rain before them.

For every IdroGEO landslide of ``benchmarks/measures/radar-2018-2025-landslides.csv``
(dated to the day, 2018-2025, scored on the DPC radar by Limen; see the README
there), this adds what the map needs to show it: its point, its date, its type
of movement and its municipality, from IdroGEO through ispra-idrogeo, and the
name of the municipality from the ISTAT boundaries. Only the movements a
rainfall threshold for shallow landslides is about are kept, as in notebook
04: slides, flows, complex landslides, areas of shallow landslides.

    uv run --group examples python tools/frane_mappa.py \\
        <Com01012025_g_WGS84.dbf> app/static/data/frane.json

The .dbf is in the ISTAT zip of the generalised boundaries at 1 January 2025
(``Limiti01012025_g.zip``, folder ``Com01012025_g``). It reads the sister
libraries, so it lives here in tools/, outside the package, and runs with the
`examples` dependency group (decision B2, #21). It needs the network for
IdroGEO.
"""

from __future__ import annotations

import asyncio
import csv
import json
import struct
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from ispra_idrogeo import IdroGEO
from ispra_idrogeo.dated import dated_landslides

from rainfall_thresholds import ISTAT_REGIONS, ITALICA_T5, macroregion_of

ROOT = Path(__file__).resolve().parent.parent
MISURE = ROOT / "benchmarks" / "measures" / "radar-2018-2025-landslides.csv"
#: The sources, as each asks to be cited (IdroGEO's own citation has the en dash).
FONTE = (
    "Frane: ISPRA – Regioni e Province Autonome, Inventario dei Fenomeni Franosi in "  # noqa: RUF001
    "Italia - IFFI ed eventi franosi, idrogeo.isprambiente.it (CC BY-SA 4.0), "
    "datate al giorno, 2018-2025. Pioggia: radar IT-DPC-SRI © Dipartimento della "
    "Protezione Civile (CC BY-SA 4.0), misurata da Limen (limen#677). Comuni: ISTAT, "
    "1° gennaio 2025 (CC BY 4.0)."
)
#: Slides, slow and rapid flows, complex, areas of shallow landslides (notebook 04).
MOVIMENTI = {2, 4, 5, 7, 11}


def comuni(dbf: Path) -> dict[int, str]:
    """ISTAT municipality code -> name, read from the .dbf of the boundaries (dBase III)."""
    data = dbf.read_bytes()
    n, header, record = struct.unpack("<IHH", data[4:12])
    campi = []
    for i in range(32, header - 1, 32):
        nome = data[i : i + 11].split(b"\0")[0].decode("ascii")
        campi.append((nome, data[i + 16]))
    out: dict[int, str] = {}
    for k in range(n):
        riga, pos, valori = data[header + k * record : header + (k + 1) * record], 1, {}
        for nome, lun in campi:
            valori[nome] = riga[pos : pos + lun].decode("utf-8", "replace").strip()
            pos += lun
        out[int(valori["PRO_COM"])] = valori["COMUNE"]
    return out


def numero(testo: str) -> float | None:
    return float(testo) if testo.strip() else None


async def leggi() -> tuple[list, dict[str, str]]:
    async with IdroGEO() as g:
        frane = await dated_landslides(g, since=date(2018, 1, 1), until=date(2025, 12, 31))
        etichette = (await g.code_labels(["tipo_movimento"], lang="it"))["tipo_movimento"]
    return frane, etichette


def main() -> None:
    dbf, out = Path(sys.argv[1]), Path(sys.argv[2])
    nomi = comuni(dbf)
    misure = {
        r["id"]: r
        for r in csv.DictReader(r for r in MISURE.open(encoding="utf-8") if not r.startswith("#"))
        if r["set"] == "idrogeo"
    }
    frane, etichette = asyncio.run(leggi())
    righe = []
    for f in frane:
        chiave = f"{f.source}:{f.id}"
        m = misure.get(chiave)
        if m is None or f.movement not in MOVIMENTI or f.lon is None:
            continue
        regione = ISTAT_REGIONS[f.region]
        area = macroregion_of(regione) or "italy"
        eccesso, durata, mm = (
            numero(m["radar_exceedance"]),
            numero(m["radar_duration_h"]),
            numero(m["radar_mm"]),
        )
        if eccesso is None:
            stato = "non_misurata"  # the radar did not cover the window
        elif eccesso <= -99:
            stato = "nessuna"  # rain measured, no rain event in the 48 hours
        else:
            stato = "sopra" if eccesso >= 0 else "sotto"
        riga = {
            "id": chiave,
            "lon": round(f.lon, 5),
            "lat": round(f.lat, 5),
            "data": f.start.isoformat(),
            "tipo": etichette.get(str(f.movement), "n.d."),
            "comune": nomi.get(f.municipality) if f.municipality else None,
            "regione": regione,
            "area": area,
            "stato": stato,
        }
        if stato in ("sopra", "sotto") and durata and mm is not None:
            riga |= {
                "radar_durata_h": durata,
                "radar_mm": round(mm, 1),
                "soglia_mm": round(ITALICA_T5[area].cumulated(durata), 1),
                "eccesso": round(eccesso, 3),
            }
        righe.append(riga)
    righe.sort(key=lambda r: (r["data"], r["id"]))
    out.write_text(
        json.dumps(
            {
                "fonte": FONTE,
                "licenza": "CC BY-SA 4.0",
                "tipi_tenuti": sorted(etichette[str(k)] for k in MOVIMENTI),
                "frane": righe,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(
        len(righe), "frane", Counter(r["stato"] for r in righe), Counter(r["area"] for r in righe)
    )


if __name__ == "__main__":
    main()
