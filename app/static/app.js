// Il banco di taratura: la mappa delle regioni (OpenStreetMap, confini ISTAT), la scheda di una
// regione, la modalità tecnica. Ogni numero viene dal server (rainfall-thresholds).
"use strict";

const STAGIONI = [["Tutto l'anno", []], ["Autunno", [9, 10, 11]], ["Inverno", [12, 1, 2]], ["Primavera", [3, 4, 5]], ["Estate", [6, 7, 8]]];
const AREA = { northern: "Nord", central: "Centro", southern: "Sud", italy: "Italia" };
const MASCHILI = new Set(["Lazio", "Molise", "Piemonte", "Veneto", "Trentino-Alto Adige", "Friuli-Venezia Giulia"]);
const OSM = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUZIONE = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> · confini ISTAT';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (x, c = 1) => x.toLocaleString("it-IT", { maximumFractionDigits: c, minimumFractionDigits: c });
const intero = (x) => x.toLocaleString("it-IT", { useGrouping: true });
const di = (r) => /^[AEIOU]/.test(r) ? `dell'${r}` : MASCHILI.has(r) ? `del ${r}` : `della ${r}`;
const nel = (r) => ["Lazio", "Trentino-Alto Adige", "Friuli-Venezia Giulia"].includes(r) ? `nel ${r}` : `in ${r}`;
const mmA = (soglia, ore) => soglia.pioggia.find((p) => p.durata_h === ore).pioggia_mm;
const areaDi = (nome) => (nome.match(/'(\w+)'/) || [])[1] || "italy";
const colore = (nome) => getComputedStyle(document.documentElement).getPropertyValue(nome).trim();

let CONFIG = null;
let CONFINI = null;
let FRANE = null;
// Le frane sulla mappa: come stava la pioggia del radar rispetto alla soglia nazionale.
const STATI = {
  sopra: { colore: "--fit", etichetta: "Pioggia sopra la soglia: l'avrebbe riconosciuta" },
  sotto: { colore: "--high", etichetta: "Pioggia sotto la soglia, secondo il radar" },
  nessuna: { colore: "--few", etichetta: "Nessuna pioggia vista dal radar nei 2 giorni prima" },
  non_misurata: { colore: "--surface", etichetta: "Pioggia non misurata" },
};
const MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];
const giorno = (iso) => { const [a, m, g] = iso.split("-").map(Number); return `${g} ${MESI[m - 1]} ${a}`; };
const stato = {
  vista: "guida",
  regione: null, p: 5,                                       // la scheda
  regioni: new Set(), stagione: 0, tipi: new Set(), pT: 5,  // modalità tecnica
  mappaT: "aff", esperta: false, eventiEnte: null,
};
const mappe = {};        // le mappe Leaflet, create quando la loro vista si apre
let attuale = null;      // {richiesta, risposta}: la soglia mostrata
let serieTesto = null;   // il file del pluviometro, letto qui e mai salvato
let costoRichiesta = null;
let sequenza = 0;

// ---- server ----
async function chiedi(url, corpo) {
  const r = await fetch(url, corpo === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo),
  });
  if (!r.ok) {
    let msg = await r.text();
    try { msg = JSON.parse(msg).errore || msg; } catch { /* testo semplice */ }
    throw new Error(msg || `errore ${r.status}`);
  }
  return r.json();
}
function mostraErrore(id, testo) { const e = $(id); e.textContent = testo; e.hidden = !testo; }

async function tara(richiesta, mostra) {
  const mia = ++sequenza;
  try {
    const risposta = await chiedi("api/taratura", richiesta);
    if (mia !== sequenza) return;           // nel frattempo è partita un'altra richiesta
    mostraErrore("errore", "");
    attuale = { richiesta, risposta };
    costoRichiesta = null;
    $("costo").hidden = true;
    $("per-quale").textContent = `Per la soglia mostrata: ${richiesta.eventi_ente ? "le frane dell'ente" : richiesta.regioni.length ? richiesta.regioni.join(", ") : "tutta Italia"}, T${num(risposta.percentile, 0)}.`;
    esporta();
    abilita();
    mostra(risposta);
  } catch (e) {
    if (mia === sequenza) mostraErrore("errore", `La soglia non si può calcolare: ${e.message}`);
  }
}

// ---- affidabilità della soglia nazionale, in parole e colori ----
function giudizio(a) {
  if (a.frane < CONFIG.minimo_frane) return { cls: "neutra", breve: "poche frane: non si può dire", colore: "--few" };
  if (a.posizione === "high") return { cls: "alta", breve: "soglia nazionale troppo alta qui", colore: "--high" };
  if (a.posizione === "low") return { cls: "bassa", breve: "soglia nazionale più prudente del necessario", colore: "--low" };
  return { cls: "ok", breve: "la soglia nazionale va bene", colore: "--fit" };
}
const LEGENDA_AFF = [["--high", "Soglia nazionale troppo alta"], ["--fit", "Va bene"], ["--low", "Più prudente del necessario"], ["--few", "Poche frane: non si può dire"]];
function legenda(id, voci) {
  $(id).innerHTML = voci.map(([c, t, o = 0.65]) => `<span><i style="background:var(${c});opacity:${o}"></i>${esc(t)}</span>`).join("");
}

// ---- mappe Leaflet ----
function nuovaMappa(id, { stile, suClic, suggerimento }) {
  // Tutto in SVG: i punti delle frane, aggiunti dopo, stanno sopra le regioni anche per i clic.
  // Zoom interi: a zoom frazionari le tessere OSM, ingrandite, lasciano giunture visibili.
  const m = L.map(id, { scrollWheelZoom: false, minZoom: 4, maxZoom: 13, zoomSnap: 1 });
  L.tileLayer(OSM, { maxZoom: 19, attribution: ATTRIBUZIONE }).addTo(m);
  const strato = L.geoJSON(CONFINI, {
    style: (f) => stile(f.properties.regione),
    onEachFeature: (f, layer) => {
      const r = f.properties.regione;
      layer.bindTooltip(() => suggerimento(r), { sticky: true, direction: "top" });
      layer.on("click", (e) => suClic(r, e.originalEvent.shiftKey || e.originalEvent.ctrlKey || e.originalEvent.metaKey));
      layer.on("mouseover", () => layer.setStyle({ weight: 3 }));
      layer.on("mouseout", () => strato.resetStyle(layer));
    },
  }).addTo(m);
  const italia = strato.getBounds();
  m.fitBounds(italia, { padding: [8, 8] });
  m.setMaxBounds(italia.pad(0.6));
  return { mappa: m, strato };
}
function stileAff(r, scelta) {
  const a = CONFIG.affidabilita[r];
  if (!a) return { stroke: false, fill: false };
  const g = giudizio(a);
  return {
    color: colore("--fg"), weight: scelta ? 3.5 : 1, opacity: 0.9,
    fillColor: colore(g.colore), fillOpacity: scelta ? 0.75 : 0.5,
    dashArray: g.cls === "neutra" ? "4 4" : null,
  };
}
function stileFrane(r, scelta) {
  const a = CONFIG.affidabilita[r];
  if (!a) return { stroke: false, fill: false };
  const top = Math.max(...Object.values(CONFIG.affidabilita).map((x) => x.frane));
  return { color: colore("--fg"), weight: scelta ? 3.5 : 1, opacity: 0.9, fillColor: colore("--primary"), fillOpacity: 0.12 + 0.68 * Math.sqrt(a.frane / top) };
}
function suggerimento(r) {
  const a = CONFIG.affidabilita[r];
  return a ? `<b>${esc(r)}</b><br>${intero(a.frane)} frane · ${esc(giudizio(a).breve)}` : esc(r);
}
function stileContorno(r, scelta) {
  // Riempimento trasparente ma presente: il clic dentro la regione resta attivo.
  return { color: colore("--contorno"), weight: scelta ? 3 : 1.3, opacity: scelta ? 0.95 : 0.75, fill: true, fillColor: colore("--primary"), fillOpacity: scelta ? 0.1 : 0 };
}
function mappaGuida() {
  if (!mappe.g) {
    mappe.g = nuovaMappa("mappa-g", {
      stile: (r) => stileContorno(r, r === stato.regione),
      suClic: (r) => apriScheda(r),
      suggerimento: (r) => `<b>${esc(r)}</b><br>tocca per la regione`,
    });
    for (const f of FRANE.frane) {
      const s = STATI[f.stato];
      L.circleMarker([f.lat, f.lon], {
        radius: 5, weight: 1.2, color: colore("--contorno"), opacity: 0.8,
        fillColor: colore(s.colore), fillOpacity: f.stato === "non_misurata" ? 0.6 : 0.9,
      }).bindTooltip(`${esc(f.comune || f.regione)} · ${giorno(f.data)}`, { direction: "top" })
        .on("click", (e) => { L.DomEvent.stopPropagation(e); apriFrana(f); })
        .addTo(mappe.g.mappa);
    }
    legenda("legenda-g", Object.values(STATI).map((s) => [s.colore, s.etichetta, 0.9]));
    const conta = (k) => FRANE.frane.filter((f) => f.stato === k).length;
    $("frane-nota").textContent = `${intero(FRANE.frane.length)} frane di IdroGEO datate al giorno, 2018–2025: scivolamenti, colate, frane complesse e aree di frane superficiali (crolli, sprofondamenti e frane non classificate sono esclusi). Pioggia del radar sopra la soglia: ${intero(conta("sopra"))}; sotto: ${intero(conta("sotto"))}; nessuna pioggia vista: ${intero(conta("nessuna"))}; non misurata: ${intero(conta("non_misurata"))}. Quasi tutte sono al Nord: IdroGEO data al giorno poche frane altrove.`;
  } else {
    mappe.g.mappa.invalidateSize();
    mappe.g.strato.setStyle((f) => stileContorno(f.properties.regione, f.properties.regione === stato.regione));
  }
}

// ---- la scheda di una frana ----
let franaAperta = null;
function apriFrana(f) {
  franaAperta = f;
  const area = AREA[f.area];
  $("frana-titolo").textContent = `Frana del ${giorno(f.data)}`;
  $("frana-dove").innerHTML = `<b>${esc(f.comune || "Comune non indicato")}</b> (${esc(f.regione)}) · ${esc(f.tipo.toLowerCase())}`;
  let esito, cls;
  if (f.stato === "sopra" || f.stato === "sotto") {
    const n = Math.round(f.radar_durata_h), ore = n === 1 ? "un'ora" : `${n} ore`;
    const sopra = f.stato === "sopra";
    cls = sopra ? "ok" : "alta";
    esito = `<div class="verdetto ${cls}"><div class="titolo">${sopra ? "La soglia l'avrebbe riconosciuta." : "Secondo il radar, la soglia non l'avrebbe riconosciuta."}</div>
      <p>Nei due giorni prima il radar della Protezione Civile ha stimato <b>${num(f.radar_mm, 1)} mm di pioggia in ${ore}</b>. Per una pioggia di quella durata la soglia nazionale del ${area} chiede <b>${num(f.soglia_mm, 1)} mm</b>: la pioggia era ${sopra ? "sopra" : "sotto"} la soglia.</p></div>`;
    const top = Math.max(f.radar_mm, f.soglia_mm) * 1.1;
    $("frana-barre").innerHTML = `<div class="barre" role="img" aria-label="Pioggia del radar ${num(f.radar_mm, 1)} mm, soglia ${num(f.soglia_mm, 1)} mm">
      <div class="barra"><span>Pioggia (radar)</span><span class="traccia"><span class="riempi" style="display:block;width:${100 * f.radar_mm / top}%;background:var(${STATI[f.stato].colore})"></span></span><span class="val">${num(f.radar_mm, 1)} mm</span></div>
      <div class="barra"><span>Soglia nazionale (${area})</span><span class="traccia"><span class="riempi" style="display:block;width:${100 * f.soglia_mm / top}%;background:var(--muted)"></span></span><span class="val">${num(f.soglia_mm, 1)} mm</span></div></div>`;
  } else {
    cls = "neutra";
    esito = f.stato === "nessuna"
      ? `<div class="verdetto neutra"><div class="titolo">Il radar non ha visto pioggia nei due giorni prima.</div><p>Nessun evento di pioggia di almeno 2 mm. La frana può essere stata innescata da pioggia più vecchia, dalla neve che si scioglie o da altre cause; oppure la pioggia c'è stata e il radar non l'ha vista.</p></div>`
      : `<div class="verdetto neutra"><div class="titolo">La pioggia di quei giorni non è misurata.</div><p>Il radar non copriva quelle ore: non sappiamo quanta pioggia sia caduta. Non vuol dire che non sia piovuto.</p></div>`;
    $("frana-barre").innerHTML = "";
  }
  $("frana-esito").innerHTML = esito;
  $("frana-fonte").textContent = `Fonte: IdroGEO (ISPRA), ${f.id}. Pioggia: radar IT-DPC-SRI della Protezione Civile, misurata da Limen.`;
  if (!$("scheda-frana").open) $("scheda-frana").showModal();
  history.replaceState(null, "", `#frana-${encodeURIComponent(f.id)}`);
}
$("chiudi-frana").addEventListener("click", () => $("scheda-frana").close());
$("scheda-frana").addEventListener("close", () => { if (location.hash.startsWith("#frana-")) history.replaceState(null, "", location.pathname); });
$("scheda-frana").addEventListener("click", (e) => { if (e.target === $("scheda-frana")) $("scheda-frana").close(); });
$("frana-regione").addEventListener("click", () => { $("scheda-frana").close(); if (franaAperta) apriScheda(franaAperta.regione); });
function mappaTecnica() {
  const stile = (r) => (stato.mappaT === "frane" ? stileFrane : stileAff)(r, stato.regioni.has(r));
  if (!mappe.t) {
    mappe.t = nuovaMappa("mappa-t", { stile, suClic: sceltaTecnica, suggerimento });
  } else {
    mappe.t.mappa.invalidateSize();
    mappe.t.strato.setStyle((f) => stile(f.properties.regione));
  }
  legenda("legenda-t", stato.mappaT === "aff" ? LEGENDA_AFF : [["--primary", "Poche frane", 0.2], ["--primary", "Molte frane", 0.8]]);
  const sel = [...stato.regioni];
  $("scelta").innerHTML = stato.eventiEnte ? 'Frane: <b>quelle dell\'ente</b> · <button type="button" class="link-btn" id="via-ente">torna al catalogo</button>'
    : sel.length ? `Scelte: <b>${esc(sel.join(", "))}</b> · <button type="button" class="link-btn" id="tutta">tutta Italia</button>` : "Scelta: <b>tutta Italia</b>";
  const t = $("tutta"); if (t) t.onclick = () => { stato.regioni.clear(); tecnica(); };
  const v = $("via-ente"); if (v) v.onclick = () => { stato.eventiEnte = null; tecnica(); };
}

// ---- grafici ----
const ETICHETTA_ORE = (d) => d < 24 ? `${d} ${d === 1 ? "ora" : "ore"}` : d === 24 ? "1 giorno" : `${d / 24} giorni`;
function graficoMm(svg, soglia, rif, etichette) {
  const W = 760, H = 320, m = { l: 52, r: 24, t: 24, b: 40 };
  const D = soglia.pioggia.map((p) => p.durata_h), last = D.length - 1;
  const top = Math.max(soglia.pioggia[last].pioggia_mm, rif.pioggia[last].pioggia_mm);
  const ymax = Math.ceil(top / 10) * 10 + 10;
  const X = (i) => m.l + i * (W - m.l - m.r) / last, Y = (v) => H - m.b - v / ymax * (H - m.t - m.b);
  let g = "";
  for (let v = 0; v <= ymax; v += 10) g += `<line class="asse" x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
  D.forEach((d, i) => { g += `<text x="${X(i)}" y="${H - m.b + 20}" text-anchor="middle">${ETICHETTA_ORE(d)}</text>`; });
  g += `<text x="12" y="${m.t - 8}">mm di pioggia</text>`;
  const pts = (s) => s.pioggia.map((p, i) => `${X(i)},${Y(p.pioggia_mm)}`).join(" ");
  g += `<polygon class="area" points="${X(0)},${Y(0)} ${pts(soglia)} ${X(last)},${Y(0)}"/><polyline class="nazionale" points="${pts(rif)}"/><polyline class="tarata" points="${pts(soglia)}"/>`;
  soglia.pioggia.forEach((p, i) => {
    // L'etichetta va dalla parte opposta alla linea nazionale, per non coprirla.
    const sotto = rif.pioggia[i].pioggia_mm > p.pioggia_mm;
    g += `<circle class="punto" cx="${X(i)}" cy="${Y(p.pioggia_mm)}" r="4.5"/><text class="val" x="${X(i)}" y="${Y(p.pioggia_mm) + (sotto ? 20 : -10)}" text-anchor="middle">${num(p.pioggia_mm, 0)}</text>`;
  });
  const yn = Y(rif.pioggia[last].pioggia_mm), yt = Y(soglia.pioggia[last].pioggia_mm), sopra = yn < yt;
  g += `<text x="${X(last) - 8}" y="${yn + (sopra ? -10 : 18)}" text-anchor="end">${esc(etichette.naz)}</text>`;
  g += `<text class="val" x="${X(last) - 28}" y="${yt + (sopra ? 36 : -24)}" text-anchor="end">${esc(etichette.tua)}</text>`;
  svg.innerHTML = g;
}
function graficoID(svg, soglia, rif, punti) {
  const W = 760, H = 320, m = { l: 52, r: 24, t: 24, b: 40 };
  const X = (d) => m.l + Math.log10(d) / 3 * (W - m.l - m.r), Y = (i) => H - m.b - (Math.log10(i) + 2) / 4 * (H - m.t - m.b);
  let g = "";
  for (let e = 0; e <= 3; e++) g += `<line class="asse" x1="${X(10 ** e)}" x2="${X(10 ** e)}" y1="${m.t}" y2="${H - m.b}"/><text x="${X(10 ** e)}" y="${H - m.b + 20}" text-anchor="middle">${10 ** e} h</text>`;
  for (let e = -2; e <= 2; e++) g += `<line class="asse" x1="${m.l}" x2="${W - m.r}" y1="${Y(10 ** e)}" y2="${Y(10 ** e)}"/><text x="${m.l - 8}" y="${Y(10 ** e) + 4}" text-anchor="end">${10 ** e}</text>`;
  g += `<text x="12" y="${m.t - 8}">I (mm/h)</text>`;
  for (const [d, e] of punti) { const i = e / d; if (d >= 1 && d <= 1000 && i >= 0.01 && i <= 100) g += `<circle class="frana" cx="${X(d)}" cy="${Y(i)}" r="2.2"/>`; }
  const linea = (s, cls) => {
    const p = [];
    for (let k = 0; k <= 60; k++) { const d = 10 ** (3 * k / 60), i = s.alpha * d ** -s.beta; if (i >= 0.01 && i <= 100) p.push(`${X(d)},${Y(i)}`); }
    return `<polyline class="${cls}" points="${p.join(" ")}"/>`;
  };
  svg.innerHTML = g + linea(rif, "nazionale") + linea(soglia, "tarata");
}

// ---- la scheda di una regione ----
function apriScheda(r) {
  stato.regione = r;
  $("elenco-regioni").value = r;
  if (mappe.g) mappe.g.strato.setStyle((f) => stileContorno(f.properties.regione, f.properties.regione === r));
  $("scheda-titolo").textContent = r;
  $("scheda-attesa").hidden = false;
  $("scheda-dati").hidden = true;
  if (!$("scheda").open) $("scheda").showModal();
  tara({ regioni: [r], percentile: stato.p }, scheda);
}
function scheda(r) {
  const reg = stato.regione, a = CONFIG.affidabilita[reg], gz = giudizio(a), area = AREA[a.area];
  const naz24 = mmA(r.riferimento, 24), v24 = mmA(r.soglia, 24);
  $("scheda-intro").innerHTML = `Nel catalogo ci sono <b>${intero(a.frane)} frane</b> ${esc(nel(reg))}, ognuna con la pioggia che l'ha preceduta. La soglia nazionale che vale qui è quella del <b>${area}</b>: chiede <b>${num(naz24, 0)} mm di pioggia in un giorno</b>, o di più se la pioggia è più breve e intensa.`;

  const su100 = Math.round(100 * a.quota), da = num(100 * a.da, 0), fino = num(100 * a.a, 0);
  const titolo = {
    neutra: `Non si può dire: le frane sono poche (${a.frane}).`,
    alta: "Probabilmente no: qui la soglia nazionale è troppo alta.",
    bassa: "Sì, ed è più prudente del necessario.",
    ok: "Sì: qui funziona come previsto.",
  }[gz.cls];
  const spiega = {
    neutra: `Con meno di ${CONFIG.minimo_frane} frane il conteggio cambia molto per caso: ${a.sotto} su ${a.frane} sotto la soglia potrebbero essere, in realtà, da ${da} a ${fino} su 100. Usate la soglia nazionale con cautela.`,
    alta: `In passato, qui, ${su100} frane su 100 sono cominciate con <b>meno pioggia</b> di quanta la soglia nazionale ne chiede. Ce ne aspettiamo 5 su 100: qui le frane partono prima, e la soglia nazionale ne lascerebbe passare troppe.`,
    bassa: `In passato, qui, solo ${su100} frane su 100 sono cominciate con meno pioggia di quanta la soglia ne chiede, contro le 5 attese. Qui le frane hanno avuto bisogno di più pioggia: la soglia nazionale le coglie, ma si supererebbe più spesso del necessario.`,
    ok: `In passato, qui, ${su100} frane su 100 sono cominciate con meno pioggia di quanta la soglia ne chiede: vicino alle 5 attese. Con ${a.frane} frane il numero vero può stare tra ${da} e ${fino} su 100.`,
  }[gz.cls];
  const punti = Array.from({ length: 100 }, (_, i) => `<i class="${i < su100 ? "sotto" : ""}${i < 5 ? " attesa" : ""}"></i>`).join("");
  $("verdetto").innerHTML = `<div class="verdetto ${gz.cls}"><div class="titolo">${titolo}</div><p>${spiega}</p></div>
    <div class="cento">
      <div><p>Immaginate <b>100 frane</b> avvenute ${esc(nel(reg))}. Quelle colorate sono cominciate con meno pioggia di quanta la soglia nazionale ne chiede: sono le frane che la soglia non avrebbe riconosciuto.</p>
      <div class="legenda-punti"><span><i style="background:var(--high)"></i>${su100} su 100: sotto la soglia, ${esc(nel(reg))}</span><span><i style="box-shadow:inset 0 0 0 2px var(--fg)"></i>5 su 100: quante ce ne aspettiamo</span></div></div>
      <div class="punti" role="img" aria-label="${su100} frane su 100 sotto la soglia nazionale; 5 su 100 attese">${punti}</div>
    </div>`;

  const pochi = r.frane < CONFIG.minimo_frane;
  const consiglio = pochi
    ? `<p><b>Non conviene ancora.</b> Con ${r.frane} frane una soglia ${esc(di(reg))} sola cambierebbe molto con poche frane in più o in meno. Meglio la soglia nazionale, oppure le frane del vostro territorio in modalità tecnica.</p>`
    : gz.cls === "alta" ? `<p><b>Sì, vi conviene.</b> Una soglia tarata sulle frane ${esc(di(reg))} si accorge delle frane che qui partono con meno pioggia.</p>`
    : gz.cls === "bassa" ? "<p><b>Può convenire.</b> Coglierebbe le stesse frane, superandosi meno spesso quando non succede niente.</p>"
    : "<p><b>Non è necessaria.</b> La soglia nazionale va già bene qui; una vostra cambierebbe poco. Potete comunque confrontarle.</p>";
  const quale = { 1: "molto prudente", 5: "prudente", 10: "meno prudente" }[stato.p];
  $("vostra").innerHTML = `${consiglio}
    <div class="confronto">
      <div class="cifra"><span class="etichetta">Soglia nazionale (${area})</span><b>${num(naz24, 0)} mm</b><span class="nota">in un giorno · non avrebbe riconosciuto ${r.sotto_riferimento.frane} delle ${r.frane} frane</span></div>
      <div class="cifra vostra"><span class="etichetta">Soglia ${esc(di(reg))} (${quale})</span><b>${num(v24, 0)} mm</b><span class="nota">in un giorno · non avrebbe riconosciuto ${r.sotto_soglia.frane} delle ${r.frane} frane</span></div>
    </div>`;
  $("vostra-didascalia").textContent = `Più la pioggia dura, più ne serve in tutto. Linea piena: la soglia ${di(reg)}; tratteggio: quella nazionale.`;
  graficoMm($("grafico-g"), r.soglia, r.riferimento, { tua: reg, naz: `nazionale ${area}` });
  $("scheda-attesa").hidden = true;
  $("scheda-dati").hidden = false;
}
$("chiudi").addEventListener("click", () => $("scheda").close());
$("scheda").addEventListener("click", (e) => { if (e.target === $("scheda")) $("scheda").close(); });  // clic fuori
$("elenco-regioni").addEventListener("change", (e) => { if (e.target.value) apriScheda(e.target.value); });
document.querySelectorAll("#perc-g [data-p]").forEach((b) => b.addEventListener("click", () => {
  stato.p = Number(b.dataset.p); premi(b.parentNode, b); apriScheda(stato.regione);
}));
document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => {
  // Gli strumenti stanno in modalità tecnica: ci si va, sulla regione della scheda.
  $("scheda").close();
  history.replaceState(null, "", "#tecnico");
  stato.regioni = new Set(stato.regione ? [stato.regione] : []);
  vista("tecnica");
  apri($(b.dataset.tab)); $("schede").scrollIntoView({ behavior: "smooth", block: "start" });
}));

// ---- modalità tecnica ----
function sceltaTecnica(r, piu) {
  stato.eventiEnte = null;
  if (piu) { stato.regioni.has(r) ? stato.regioni.delete(r) : stato.regioni.add(r); }
  else if (stato.regioni.size === 1 && stato.regioni.has(r)) stato.regioni.clear();
  else stato.regioni = new Set([r]);
  if (stato.regioni.size === 1) stato.regione = [...stato.regioni][0];
  tecnica();
}
function tecnica() {
  mappaTecnica();
  const richiesta = {
    regioni: [...stato.regioni], mesi: STAGIONI[stato.stagione][1], tipi: [...stato.tipi], percentile: stato.pT,
  };
  if (stato.eventiEnte) richiesta.eventi_ente = stato.eventiEnte;
  tara(richiesta, tecnicaRisultato);
}
function tecnicaRisultato(r) {
  const area = areaDi(r.riferimento.nome), n = r.frane;
  $("k-n").textContent = intero(n);
  const ke = $("k-n-esito");
  ke.className = `esito ${n < CONFIG.minimo_frane ? "scarso" : "ok"}`;
  ke.textContent = `${r.origine} · ${n < CONFIG.minimo_frane ? `n < ${CONFIG.minimo_frane}` : `n ≥ ${CONFIG.minimo_frane}`}`;
  $("k-ab").textContent = `${num(r.soglia.alpha, 2)} · D^−${num(r.soglia.beta, 3)}`;
  $("k-ab-nota").textContent = `I in mm/h, D in ore · T${num(r.percentile, 0)}`;
  $("k-24").innerHTML = `${num(mmA(r.soglia, 24), 1)} <small>mm</small>`;
  $("k-24-naz").textContent = `T5 nazionale ${AREA[area]}: ${num(mmA(r.riferimento, 24), 1)} mm`;
  if (stato.esperta) {
    graficoID($("grafico-t"), r.soglia, r.riferimento, r.punti);
    $("didascalia-t").textContent = "Ogni punto è una frana: durata e intensità media della sua pioggia, su scala logaritmica. Piena: soglia tarata; tratteggio: T5 nazionale.";
  } else {
    graficoMm($("grafico-t"), r.soglia, r.riferimento, { tua: `T${num(r.percentile, 0)} tarata`, naz: `T5 ${AREA[area]}` });
    $("didascalia-t").textContent = "mm che la soglia chiede, per durata. Piena: soglia tarata; tratteggio: T5 nazionale.";
  }
  const voci = [
    ...r.avvertenze.map((t) => [t, t.startsWith("Solo ")]),
    [`Sotto la soglia tarata: ${r.sotto_soglia.frane} frane (${num(100 * r.sotto_soglia.quota, 1)} %); sotto la T5 nazionale: ${r.sotto_riferimento.frane} (${num(100 * r.sotto_riferimento.quota, 1)} %).`, false],
  ];
  $("avvertenze").innerHTML = voci.map(([t, f]) => `<li${f ? ' class="forte"' : ""}>${esc(t)}</li>`).join("");
  const sel = [...stato.regioni], ka = $("k-aff-esito");
  if (sel.length === 1 && !stato.eventiEnte) {
    const a = CONFIG.affidabilita[sel[0]], gz = giudizio(a);
    $("k-aff").innerHTML = `${num(100 * a.quota, 1)} <small>% sotto</small>`;
    ka.className = `esito ${gz.cls}`; ka.textContent = `${gz.breve} · IC95 ${num(100 * a.da, 0)}–${num(100 * a.a, 0)} %`;
  } else {
    $("k-aff").innerHTML = "<small>una regione</small>";
    ka.className = "esito neutra"; ka.textContent = "sceglietene una sola";
  }
}
function filtro(contenitore, etichetta, attivo, azione) {
  const b = document.createElement("button");
  b.type = "button"; b.className = "filtro"; b.textContent = etichetta; b.setAttribute("aria-pressed", String(attivo));
  b.addEventListener("click", azione); contenitore.appendChild(b);
}
function filtri() {
  $("stagioni").replaceChildren();
  STAGIONI.forEach(([nome], i) => filtro($("stagioni"), nome, stato.stagione === i, () => { stato.stagione = i; filtri(); tecnica(); }));
  $("tipi").replaceChildren();
  filtro($("tipi"), "Tutti", stato.tipi.size === 0, () => { stato.tipi.clear(); filtri(); tecnica(); });
  for (const [k, nome] of Object.entries(CONFIG.tipi)) {
    filtro($("tipi"), nome, stato.tipi.has(k), () => { stato.tipi.has(k) ? stato.tipi.delete(k) : stato.tipi.add(k); filtri(); tecnica(); });
  }
}
function premi(gruppo, btn) { gruppo.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === btn))); }
$("m-aff").addEventListener("click", (e) => { stato.mappaT = "aff"; premi(e.target.parentNode, e.target); mappaTecnica(); });
$("m-frane").addEventListener("click", (e) => { stato.mappaT = "frane"; premi(e.target.parentNode, e.target); mappaTecnica(); });
$("g-mm").addEventListener("click", (e) => { stato.esperta = false; premi(e.target.parentNode, e.target); if (attuale) tecnicaRisultato(attuale.risposta); });
$("g-id").addEventListener("click", (e) => { stato.esperta = true; premi(e.target.parentNode, e.target); if (attuale) tecnicaRisultato(attuale.risposta); });
document.querySelectorAll("#perc-t [data-p]").forEach((b) => b.addEventListener("click", () => { stato.pT = Number(b.dataset.p); premi(b.parentNode, b); tecnica(); }));
$("usa-ente").addEventListener("click", () => {
  const righe = $("eventi-ente").value.split("\n").map((r) => r.trim()).filter(Boolean).map((r) => r.split(/[;,\s]+/).map(Number));
  stato.eventiEnte = righe.length ? righe : null;
  tecnica();
});

// ---- schede: falsi allarmi, relazione, esporta ----
const TABS = [...document.querySelectorAll('[role="tab"]')];
function apri(tab) {
  TABS.forEach((t) => { const on = t === tab; t.setAttribute("aria-selected", String(on)); $(t.getAttribute("aria-controls")).hidden = !on; });
}
TABS.forEach((t) => t.addEventListener("click", () => apri(t)));
function abilita() {
  $("misura").disabled = !(attuale && serieTesto);
  $("scrivi").disabled = !(attuale && CONFIG.relazione);
}
function leggiFile(file) {
  if (!file) return;
  const lettore = new FileReader();
  lettore.onload = () => { serieTesto = String(lettore.result); $("file-nome").textContent = `Caricato: ${file.name}`; abilita(); };
  lettore.onerror = () => mostraErrore("errore-costo", "Il file non si riesce a leggere.");
  lettore.readAsText(file);
}
$("file-serie").addEventListener("change", (e) => leggiFile(e.target.files[0]));
const carica = $("carica");
carica.addEventListener("dragover", (e) => { e.preventDefault(); carica.classList.add("sopra"); });
carica.addEventListener("dragleave", () => carica.classList.remove("sopra"));
carica.addEventListener("drop", (e) => { e.preventDefault(); carica.classList.remove("sopra"); leggiFile(e.dataTransfer.files[0]); });
$("misura").addEventListener("click", async () => {
  mostraErrore("errore-costo", "");
  if (!attuale || !serieTesto) return;
  const richiesta = { serie: serieTesto, frane: $("frane-date").value.split("\n") };
  let c;
  try {
    c = await chiedi("api/costo", { ...richiesta, alpha: attuale.risposta.soglia.alpha, beta: attuale.risposta.soglia.beta });
  } catch (e) { mostraErrore("errore-costo", `Il conto non si può fare: ${e.message}`); return; }
  costoRichiesta = richiesta;
  const quota = typeof c.quota_eventi_in_allerta === "number" ? `${num(100 * c.quota_eventi_in_allerta, 1)} % degli eventi` : c.quota_eventi_in_allerta;
  const perFrana = typeof c.allerte_per_frana_colta === "number" ? num(c.allerte_per_frana_colta, 1) : c.allerte_per_frana_colta;
  const passi = [
    ["Eventi di pioggia", intero(c.eventi_di_pioggia), `${intero(c.ore_non_misurate)} ore non misurate`],
    ["Sopra la soglia", intero(c.allerte), quota],
    ["Frane colte", `${intero(c.frane_colte)} di ${intero(c.frane)}`, `${intero(c.frane_mancate)} mancate`],
    ["Superamenti per frana colta", perFrana, "più è alto, più la soglia si supera a vuoto"],
  ];
  $("imbuto").innerHTML = passi.map(([e, v, n]) => `<div><span class="etichetta">${esc(e)}</span><b>${esc(v)}</b><span class="nota">${esc(n)}</span></div>`).join("");
  const note = [`Periodo: ${c.periodo[0].slice(0, 10)} → ${c.periodo[1].slice(0, 10)}.`];
  if (c.frane_fuori_periodo) note.push(`${c.frane_fuori_periodo} frane fuori dal periodo della serie.`);
  if (c.frane_senza_pioggia_misurata) note.push(`${c.frane_senza_pioggia_misurata} frane senza pioggia misurata: né colte né mancate.`);
  $("costo-note").textContent = note.join(" ");
  $("costo").hidden = false;
});
$("scrivi").addEventListener("click", async () => {
  mostraErrore("errore-relazione", "");
  if (!attuale) return;
  $("scrivi").disabled = true; $("attesa").hidden = false;
  try {
    const r = await fetch("api/relazione", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ taratura: attuale.richiesta, costo: costoRichiesta }),
    });
    const c = await r.json().catch(() => ({}));
    if (!r.ok) {
      let msg = c.errore || `errore ${r.status}`;
      if (c.numeri) msg += ` Numeri sbagliati: ${c.numeri.map((n) => n.said).join(", ")}.`;
      throw new Error(msg);
    }
    $("testo-relazione").textContent = c.testo;   // testo, mai HTML
    $("controllo").textContent = `Numeri controllati (${c.modello}, ${c.controllo.tentativi === 1 ? "prima stesura" : "dopo una riscrittura"})`;
    const link = $("scarica-relazione");
    if (link.href.startsWith("blob:")) URL.revokeObjectURL(link.href);
    link.href = URL.createObjectURL(new Blob([c.testo], { type: "text/markdown;charset=utf-8" }));
    $("relazione").hidden = false;
  } catch (e) {
    mostraErrore("errore-relazione", `La bozza non è stata scritta: ${e.message}`);
  } finally {
    $("attesa").hidden = true; abilita();
  }
});
async function esporta() {
  const r = attuale.risposta;
  const q = new URLSearchParams({ alpha: r.soglia.alpha, beta: r.soglia.beta, percentile: r.percentile, frane: r.frane, origine: r.origine });
  const a = $("esporta");
  a.href = `api/esporta?${q}`; a.setAttribute("download", "soglia.yaml"); a.removeAttribute("aria-disabled");
  try { $("yaml").textContent = await (await fetch(a.href)).text(); } catch { /* l'anteprima è facoltativa */ }
}

// ---- viste e avvio ----
function vista(v) {
  stato.vista = v;
  $("guida").hidden = v !== "guida"; $("tecnica").hidden = v !== "tecnica";
  $("v-guida").setAttribute("aria-pressed", String(v === "guida"));
  $("v-tecnica").setAttribute("aria-pressed", String(v === "tecnica"));
  // Falsi allarmi, relazione ed esporta servono ai tecnici: solo in modalità tecnica.
  $("schede").hidden = v !== "tecnica";
  if (v === "tecnica") {
    if (stato.regione && !stato.regioni.size) stato.regioni = new Set([stato.regione]);
    tecnica();
  } else {
    mappaGuida();
  }
}
// #tecnico apre la modalità tecnica: un link si può salvare o mandare a un collega.
$("v-guida").addEventListener("click", () => { history.replaceState(null, "", location.pathname); vista("guida"); });
$("v-tecnica").addEventListener("click", () => { history.replaceState(null, "", "#tecnico"); vista("tecnica"); });
$("vai-tecnica").addEventListener("click", () => { $("scheda").close(); history.replaceState(null, "", "#tecnico"); vista("tecnica"); scrollTo(0, 0); });

async function avvio() {
  [CONFIG, CONFINI, FRANE] = await Promise.all([chiedi("api/config"), chiedi("data/regioni.geojson"), chiedi("data/frane.json")]);
  if (CONFIG.ente) { $("ente").textContent = CONFIG.ente; document.title = `${CONFIG.ente} · banco di taratura`; }
  $("bollettino").href = CONFIG.bollettino;
  $("relazione-spenta").hidden = CONFIG.relazione;
  const totale = Object.values(CONFIG.affidabilita).reduce((s, a) => s + a.frane, 0);
  $("n-catalogo").textContent = intero(totale);
  for (const r of Object.keys(CONFIG.affidabilita).sort((a, b) => a.localeCompare(b, "it"))) $("elenco-regioni").add(new Option(r, r));
  filtri();
  vista(location.hash === "#tecnico" ? "tecnica" : "guida");
  // #frana-<id> apre la scheda di una frana: un link si può mandare a un collega.
  const frana = location.hash.startsWith("#frana-") && FRANE.frane.find((f) => f.id === decodeURIComponent(location.hash.slice(7)));
  if (frana && stato.vista === "guida") apriFrana(frana);
  else if (stato.vista === "guida" && CONFIG.regione && CONFIG.affidabilita[CONFIG.regione]) apriScheda(CONFIG.regione);
}
avvio().catch((e) => mostraErrore("errore", `La pagina non riesce a leggere la configurazione: ${e.message}`));
