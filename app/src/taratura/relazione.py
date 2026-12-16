"""La relazione tecnica: Claude scrive la bozza, i numeri li controlla il codice.

Il flusso:

1. il banco calcola la soglia e, se l'ente l'ha misurato, il costo in falsi
   allarmi (le stesse funzioni di ``/api/taratura`` e ``/api/costo``);
2. :func:`fatti` ne fa un dizionario con le unità nei nomi delle chiavi
   (``_mm``, ``_mm_h``, ``_h``, ``_pct``): sono i soli numeri che la bozza
   può citare;
3. Claude scrive la bozza in italiano dai fatti;
4. :func:`rainfall_thresholds.check.check_text` cerca ogni numero della bozza
   fra i fatti, con la sua unità. Se ne trova di inventati, arrotondati male o
   nell'unità sbagliata, chiede a Claude una sola riscrittura; se sbaglia
   ancora, la bozza non si mostra.

A Claude vanno solo i fatti, cioè numeri riassunti: mai la serie oraria del
pluviometro né le date delle frane dell'ente. La regola sull'allerta e la nota
sulla provenienza non le scrive il modello: il codice le aggiunge in fondo.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from rainfall_thresholds import __version__
from rainfall_thresholds.check import Misquote, check_text

#: Il modello, cambiabile con ``TARATURA_MODELLO``.
MODELLO_DEFAULT = "claude-opus-5-5"
#: Le riscritture concesse dopo la prima bozza.
RISCRITTURE = 1

SISTEMA = """\
Scrivi la bozza di una relazione tecnica per un ente locale italiano (un
comune, una provincia, una regione) che ha tarato una soglia di pioggia per le
frane superficiali con il «banco di taratura» di rainfall-thresholds. La
leggeranno tecnici e amministratori: frasi brevi, italiano semplice, niente
gergo inutile.

Ricevi i FATTI in JSON. Regole:

- Cita solo numeri che sono nei FATTI, con la loro unità: il nome della chiave
  la dice (_mm è un totale in millimetri, _mm_h un'intensità in mm/h, _h ore,
  _pct una percentuale). Un totale e un'intensità sono cose diverse: non
  scrivere mai mm/h per un numero in mm.
- Non calcolare numeri nuovi: niente somme, differenze, rapporti, medie. Puoi
  scrivere un numero con meno decimali. Se un confronto ti serve, fallo a
  parole («più alta», «più bassa»).
- Scrivi i numeri all'italiana, con la virgola decimale (47,9 mm).
- Se costo.stato è «non misurato», scrivi che il costo in falsi allarmi non è
  misurato e perché. Non stimarlo e non dire che è basso o alto.
- Una soglia superata non è un'allerta. Non scrivere che la soglia «allerta»,
  «prevede» frane o indica un pericolo in un luogo. Nel costo, «allerte» vuol
  dire solo eventi di pioggia sopra soglia: dillo la prima volta che la parola
  compare.
- Riporta tutte le avvertenze dei fatti, senza ammorbidirle.
- Non citare leggi, norme, delibere, articoli scientifici o persone che non
  sono nei fatti. Non inventare date, firme o nomi. Non scrivere numeri di
  versione di programmi.
- Non scrivere la regola sull'allerta in chiusura né una nota sulla
  provenienza: le aggiunge il programma.

Forma: Markdown. Un titolo (#) con il nome dell'ente se c'è, poi queste
sezioni (##): 1. Scopo; 2. Dati; 3. Metodo; 4. La soglia, con una tabella
durata, pioggia, intensità e la stessa riga della soglia di riferimento;
5. Il costo in falsi allarmi; 6. Limiti e avvertenze; 7. Come usarla.
Al massimo 900 parole.
"""

RISCRIVI = """\
Nella bozza qui sotto il controllo ha trovato numeri che non sono nei FATTI, o
che hanno l'unità sbagliata. Riscrivi la relazione intera, con le stesse
regole, correggendo questi punti (usa il numero dei fatti, oppure dillo a
parole):

{errori}

BOZZA:
{bozza}
"""


class Client(Protocol):
    """Quello che serve del client Anthropic: ``beta.messages.create``."""

    @property
    def beta(self) -> Any: ...


@dataclass(frozen=True, slots=True)
class Relazione:
    testo: str
    modello: str
    tentativi: int


class BozzaNonFedeleError(Exception):
    """La bozza cita ancora numeri che non sono nei fatti."""

    def __init__(self, errori: list[Misquote]) -> None:
        super().__init__(f"{len(errori)} numeri non sono nei fatti")
        self.errori = errori


class BozzaNonScrittaError(Exception):
    """Claude non ha scritto la bozza (rifiuto, testo troncato o vuoto)."""


def modello() -> str:
    return os.environ.get("TARATURA_MODELLO", "").strip() or MODELLO_DEFAULT


def attiva() -> bool:
    """La relazione è disponibile: ``TARATURA_RELAZIONE`` o una credenziale Anthropic.

    ``TARATURA_RELAZIONE=0`` la spegne anche con la chiave; ``=1`` la accende
    anche senza variabili di chiave (un profilo ``ant auth login``).
    """
    scelta = os.environ.get("TARATURA_RELAZIONE", "").strip().lower()
    if scelta in {"0", "no", "false"}:
        return False
    if scelta in {"1", "si", "sì", "yes", "true"}:
        return True
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _pct(quota: float | str) -> float | str:
    return quota if isinstance(quota, str) else round(100 * quota, 1)


def fatti(
    taratura: dict[str, Any],
    costo: dict[str, Any] | None,
    *,
    ente: str | None,
    filtro: dict[str, Any],
) -> dict[str, Any]:
    """I fatti che la bozza può citare, dai risultati del banco."""
    misurato = costo is not None
    out: dict[str, Any] = {
        "ente": ente or "non indicato",
        # Senza versione: «0.8.0» nel testo si leggerebbe come un numero. La dice la chiusura.
        "strumento": "rainfall-thresholds, banco di taratura",
        "frane": {
            "origine": taratura["origine"],
            "numero": taratura["frane"],
            "regioni": filtro.get("regioni") or "tutta Italia",
            "mesi": filtro.get("mesi") or "tutti",
            "tipi": filtro.get("tipi") or "tutti",
        },
        "metodo": {
            "legge": "I = alpha · D^(-beta), I in mm/h, D in ore (Caine)",
            "percentile_pct": taratura["percentile"],
            "stima": "frequentista: retta sui logaritmi, poi spostata al percentile dei residui",
            "fonte_dati": "e-ITALICA v4 (Brunetti et al. 2024), pioggia dal pluviometro "
            "più vicino alla frana",
        },
        "soglia": taratura["soglia"],
        "soglia_centrale": taratura["centrale"],
        "sotto_soglia": {
            "frane": taratura["sotto_soglia"]["frane"],
            "quota_pct": _pct(taratura["sotto_soglia"]["quota"]),
        },
        "riferimento": taratura["riferimento"],
        "avvertenze": taratura["avvertenze"],
    }
    if not misurato:
        out["costo"] = {"stato": "non misurato", "perche": taratura["costo"]["perche"]}
        return out
    assert costo is not None
    out["costo"] = {
        "stato": "misurato",
        # I numeri della regola come fatti: dentro le frasi il controllo non li vede.
        "unita": "l'evento di pioggia, separato dal successivo da una pausa senza pioggia",
        "pausa_senza_pioggia_h": costo["pausa_senza_pioggia_h"],
        "evento_minimo_mm": costo["evento_minimo_mm"],
        "regola": "una frana è colta se un evento sopra soglia finisce nella finestra prima",
        "finestra_h": costo["finestra_h"],
        "periodo": costo["periodo"],
        "eventi_di_pioggia": costo["eventi_di_pioggia"],
        "allerte": costo["allerte"],
        "quota_eventi_in_allerta_pct": _pct(costo["quota_eventi_in_allerta"]),
        "frane": costo["frane"],
        "frane_colte": costo["frane_colte"],
        "frane_mancate": costo["frane_mancate"],
        "frane_fuori_periodo": costo["frane_fuori_periodo"],
        "frane_senza_pioggia_misurata": costo["frane_senza_pioggia_misurata"],
        "allerte_per_frana_colta": costo["allerte_per_frana_colta"],
        "ore_non_misurate_h": costo["ore_non_misurate"],
    }
    return out


def _testo(risposta: Any) -> str:
    if risposta.stop_reason == "refusal":
        raise BozzaNonScrittaError("Claude ha rifiutato di scrivere la relazione")
    if risposta.stop_reason == "max_tokens":
        raise BozzaNonScrittaError("la relazione è stata troncata")
    testo = "".join(b.text for b in risposta.content if b.type == "text").strip()
    if not testo:
        raise BozzaNonScrittaError("Claude non ha scritto nulla")
    return testo


def _chiedi(client: Client, prompt: str) -> str:
    risposta = client.beta.messages.create(
        model=modello(),
        max_tokens=8000,
        # Su un rifiuto la stessa richiesta passa a un altro modello, nella stessa chiamata.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium"},
        system=SISTEMA,
        messages=[{"role": "user", "content": prompt}],
    )
    return _testo(risposta)


def _fatti_json(f: dict[str, Any]) -> str:
    return "FATTI:\n" + json.dumps(f, ensure_ascii=False, indent=2, sort_keys=True)


def _errori(errori: list[Misquote]) -> str:
    righe = []
    for e in errori:
        if e.fault == "unit":
            righe.append(f"- «{e.said}»: il numero c'è, ma in un'altra unità ({e.key})")
        elif e.fault == "rounded":
            righe.append(f"- «{e.said}»: arrotondato male, il fatto è {e.fact} ({e.key})")
        else:
            righe.append(f"- «{e.said}»: non è nei fatti (se è un codice o una versione, toglilo)")
    return "\n".join(righe)


def chiusura(regola: str) -> str:
    """Quello che il codice aggiunge in fondo, sempre uguale."""
    return (
        "\n\n---\n\n"
        f"**{regola}**\n\n"
        f"*Bozza scritta con Claude ({modello()}) dai numeri calcolati da rainfall-thresholds "
        f"{__version__}. Ogni numero del testo è stato confrontato con i calcoli, con la sua "
        "unità. Resta una bozza: va riletta e firmata da un tecnico dell'ente.*\n"
    )


def scrivi(client: Client, f: dict[str, Any], *, regola: str) -> Relazione:
    """La bozza fedele ai fatti, con la chiusura. :class:`BozzaNonFedeleError` se non ci riesce."""
    base = _fatti_json(f)
    bozza = _chiedi(client, base)
    errori = check_text(bozza, f, lang="it")
    tentativi = 1
    while errori and tentativi <= RISCRITTURE:
        bozza = _chiedi(
            client, base + "\n\n" + RISCRIVI.format(errori=_errori(errori), bozza=bozza)
        )
        errori = check_text(bozza, f, lang="it")
        tentativi += 1
    if errori:
        raise BozzaNonFedeleError(errori)
    return Relazione(testo=bozza + chiusura(regola), modello=modello(), tentativi=tentativi)


def errori_json(errori: list[Misquote]) -> list[dict[str, Any]]:
    return [asdict(e) for e in errori]
