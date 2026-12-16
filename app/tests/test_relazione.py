"""La relazione tecnica, con un Claude finto: si controllano i fatti e il controllo dei numeri."""

from __future__ import annotations

import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from starlette.testclient import TestClient
from taratura import api, relazione

from rainfall_thresholds import __version__
from rainfall_thresholds.check import check_text

SERIE = "\n".join(
    ["ora,mm"]
    + [f"2026-10-09T{h:02d}:00,0" for h in range(24)]
    + [f"2026-10-10T{h:02d}:00,{v}" for h, v in enumerate([12, 15, 14, 10, 8, 0, 0, 0])]
)


def _fatti_del(prompt: str) -> dict[str, Any]:
    inizio = prompt.index("{")
    fatti, _ = json.JSONDecoder().raw_decode(prompt[inizio:])
    assert isinstance(fatti, dict)
    return fatti


def _fedele(prompt: str) -> str:
    f = _fatti_del(prompt)
    riga = next(r for r in f["soglia"]["pioggia"] if r["durata_h"] == 24)
    mm = f"{riga['pioggia_mm']:.1f}".replace(".", ",")
    return f"# Relazione\n\nIn 24 ore la soglia chiede {mm} mm, su {f['frane']['numero']} frane."


class Claude:
    """Un client finto: risponde con le bozze date, una per chiamata, e le ricorda."""

    def __init__(self, *bozze: Callable[[str], str] | str, stop: str = "end_turn") -> None:
        self.bozze = list(bozze)
        self.stop = stop
        self.chiamate: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw: Any) -> SimpleNamespace:
        self.chiamate.append(kw)
        prompt = kw["messages"][0]["content"]
        bozza = self.bozze.pop(0)
        testo = bozza(prompt) if callable(bozza) else bozza
        return SimpleNamespace(
            stop_reason=self.stop, content=[SimpleNamespace(type="text", text=testo)]
        )


@pytest.fixture
def con_claude(monkeypatch: pytest.MonkeyPatch) -> Callable[[Claude], TestClient]:
    monkeypatch.setenv("TARATURA_ENTE", "Comune di Prova")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "finta")
    monkeypatch.delenv("TARATURA_RELAZIONE", raising=False)
    monkeypatch.delenv("TARATURA_MODELLO", raising=False)

    def fai(finto: Claude) -> TestClient:
        monkeypatch.setattr(api, "cliente", lambda: finto)
        return TestClient(api.app)

    return fai


LIGURIA = {"taratura": {"regioni": ["Liguria"], "percentile": 5}}


def test_senza_chiave_la_relazione_non_c_e(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("TARATURA_RELAZIONE", raising=False)
    c = TestClient(api.app)
    assert c.get("/api/config").json()["relazione"] is False
    r = c.post("/api/relazione", json=LIGURIA)
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["errore"]


@pytest.mark.parametrize(
    ("valore", "chiave", "attesa"),
    [("0", "k", False), ("1", None, True), ("", "k", True), ("", None, False)],
)
def test_si_accende_e_si_spegne(
    monkeypatch: pytest.MonkeyPatch, valore: str, chiave: str | None, attesa: bool
) -> None:
    monkeypatch.setenv("TARATURA_RELAZIONE", valore)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    if chiave:
        monkeypatch.setenv("ANTHROPIC_API_KEY", chiave)
    else:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert relazione.attiva() is attesa


def test_una_bozza_fedele_passa_con_la_regola_in_fondo(
    con_claude: Callable[[Claude], TestClient],
) -> None:
    finto = Claude(_fedele)
    r = con_claude(finto).post("/api/relazione", json=LIGURIA)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["controllo"] == {"fedele": True, "tentativi": 1}
    assert corpo["modello"] == "claude-opus-5-5"
    assert corpo["testo"].startswith("# Relazione")
    assert "Una soglia superata non è un'allerta" in corpo["testo"]
    assert "va riletta e firmata" in corpo["testo"]
    # La richiesta: Opus 5.5, il fallback sui rifiuti, i fatti nel messaggio.
    (chiamata,) = finto.chiamate
    assert chiamata["model"] == "claude-opus-5-5"
    assert chiamata["fallbacks"] == "default"
    assert chiamata["betas"] == ["server-side-fallback-2026-07-01"]
    assert "Una soglia superata non è un'allerta" in chiamata["system"]
    assert _fatti_del(chiamata["messages"][0]["content"])["ente"] == "Comune di Prova"


def test_i_fatti_senza_costo_dicono_non_misurato(
    con_claude: Callable[[Claude], TestClient],
) -> None:
    finto = Claude(_fedele)
    f = con_claude(finto).post("/api/relazione", json=LIGURIA).json()["fatti"]
    assert f["costo"]["stato"] == "non misurato"
    assert f["frane"]["regioni"] == ["Liguria"]
    assert f["metodo"]["percentile_pct"] == 5
    assert 0 < f["sotto_soglia"]["quota_pct"] < 100  # in percento, non in quota


def test_il_costo_si_ricalcola_con_la_soglia_tarata(
    con_claude: Callable[[Claude], TestClient],
) -> None:
    finto = Claude(_fedele)
    corpo = {
        **LIGURIA,
        # alpha e beta della pagina sono ignorati: vale la soglia appena tarata.
        "costo": {"alpha": 999, "beta": 9, "serie": SERIE, "frane": ["2026-10-10"]},
    }
    f = con_claude(finto).post("/api/relazione", json=corpo).json()["fatti"]
    c = f["costo"]
    assert c["stato"] == "misurato"
    assert c["eventi_di_pioggia"] == 1 and c["frane"] == 1
    assert c["finestra_h"] == 72
    assert (c["pausa_senza_pioggia_h"], c["evento_minimo_mm"]) == (6, 2.0)
    testo = "Un evento chiede una pausa di 6 ore e almeno 2 mm; finestra di 72 ore."
    assert check_text(testo, f, lang="it") == []
    # Alla pagina va il riassunto: la serie e le date delle frane non escono.
    prompt = finto.chiamate[0]["messages"][0]["content"]
    assert "2026-10-10T03:00" not in prompt.split("periodo")[0]
    assert "ora,mm" not in prompt


def test_un_numero_inventato_si_corregge_con_una_riscrittura(
    con_claude: Callable[[Claude], TestClient],
) -> None:
    finto = Claude("In 24 ore la soglia chiede 999 mm.", _fedele)
    r = con_claude(finto).post("/api/relazione", json=LIGURIA)
    assert r.status_code == 200
    assert r.json()["controllo"]["tentativi"] == 2
    seconda = finto.chiamate[1]["messages"][0]["content"]
    assert "«999 mm»: non è nei fatti" in seconda and "BOZZA:" in seconda


def test_se_sbaglia_ancora_la_bozza_non_si_mostra(
    con_claude: Callable[[Claude], TestClient],
) -> None:
    finto = Claude("Servono 999 mm.", "Servono 998 mm.")
    r = con_claude(finto).post("/api/relazione", json=LIGURIA)
    assert r.status_code == 422
    corpo = r.json()
    assert "testo" not in corpo
    assert corpo["numeri"][0]["said"] == "998 mm"
    assert corpo["numeri"][0]["fault"] == "invented"


def test_un_unita_sbagliata_e_spiegata_nella_riscrittura() -> None:
    f = {"soglia": {"pioggia": [{"durata_h": 24, "pioggia_mm": 47.9}]}}
    errori = check_text("Servono 47,9 mm/h.", f, lang="it")
    assert "in un'altra unità" in relazione._errori(errori)


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_rifiuto_e_troncatura_sono_un_502(
    con_claude: Callable[[Claude], TestClient], stop: str
) -> None:
    r = con_claude(Claude("testo", stop=stop)).post("/api/relazione", json=LIGURIA)
    assert r.status_code == 502


def test_una_risposta_vuota_e_un_502(con_claude: Callable[[Claude], TestClient]) -> None:
    assert con_claude(Claude("  ")).post("/api/relazione", json=LIGURIA).status_code == 502


def test_gli_errori_dell_api_sono_un_502(
    con_claude: Callable[[Claude], TestClient],
) -> None:
    import anthropic
    import httpx2

    richiesta = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")

    def stato(_: str) -> str:
        raise anthropic.InternalServerError(
            "giù", response=httpx2.Response(500, request=richiesta), body=None
        )

    def rete(_: str) -> str:
        raise anthropic.APIConnectionError(request=richiesta)

    for guasto, parola in ((stato, "500"), (rete, "raggiungibile")):
        r = con_claude(Claude(guasto)).post("/api/relazione", json=LIGURIA)
        assert r.status_code == 502 and parola in r.json()["errore"]


def test_il_modello_si_cambia(
    con_claude: Callable[[Claude], TestClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TARATURA_MODELLO", "claude-sonnet-5-5")
    finto = Claude(_fedele)
    corpo = con_claude(finto).post("/api/relazione", json=LIGURIA).json()
    assert corpo["modello"] == "claude-sonnet-5-5"
    assert finto.chiamate[0]["model"] == "claude-sonnet-5-5"


def test_i_fatti_non_hanno_numeri_di_versione(con_claude: Callable[[Claude], TestClient]) -> None:
    # Una prova vera: Claude citava «rainfall-thresholds 0.8.0» e il controllo leggeva «0».
    f = con_claude(Claude(_fedele)).post("/api/relazione", json=LIGURIA).json()["fatti"]
    assert f["strumento"] == "rainfall-thresholds, banco di taratura"
    assert __version__ in relazione.chiusura("regola")
