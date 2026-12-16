// Il banco di taratura: percorso guidato e modalità tecnica sulla stessa API.
// Ogni numero viene dal server (rainfall-thresholds); la pagina lo mostra e lo spiega.
"use strict";

const TESSERE = {
  "Valle d'Aosta": [0, 0, "VdA"], "Lombardia": [1, 0, "Lom"], "Trentino-Alto Adige": [2, 0, "TAA"],
  "Veneto": [3, 0, "Ven"], "Friuli-Venezia Giulia": [4, 0, "FVG"], "Piemonte": [0, 1, "Pie"],
  "Emilia-Romagna": [1.5, 1, "EmR"], "Liguria": [0, 2, "Lig"], "Toscana": [1, 2, "Tos"],
  "Umbria": [2, 2, "Umb"], "Marche": [3, 2, "Mar"], "Lazio": [2, 3, "Laz"], "Abruzzo": [3, 3, "Abr"],
  "Molise": [4, 3, "Mol"], "Sardegna": [0, 4.2, "Sar"], "Campania": [3, 4, "Cam"], "Puglia": [4.5, 4, "Pug"],
  "Basilicata": [4, 5, "Bas"], "Calabria": [4, 6, "Cal"], "Sicilia": [3, 7, "Sic"],
};
const STAGIONI = [["Tutto l'anno", []], ["Autunno", [9, 10, 11]], ["Inverno", [12, 1, 2]], ["Primavera", [3, 4, 5]], ["Estate", [6, 7, 8]]];
const AREA = { northern: "Nord", central: "Centro", southern: "Sud", italy: "Italia" };
const MASCHILI = new Set(["Lazio", "Molise", "Piemonte", "Veneto", "Trentino-Alto Adige", "Friuli-Venezia Giulia"]);
const SVG = "http://www.w3.org/2000/svg";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (x, c = 1) => x.toLocaleString("it-IT", { maximumFractionDigits: c, minimumFractionDigits: c });
const intero = (x) => x.toLocaleString("it-IT");
const di = (r) => /^[AEIOU]/.test(r) ? `dell'${r}` : MASCHILI.has(r) ? `del ${r}` : `della ${r}`;
const nel = (r) => ["Lazio", "Trentino-Alto Adige", "Friuli-Venezia Giulia"].includes(r) ? `nel ${r}` : `in ${r}`;
const mmA = (soglia, ore) => soglia.pioggia.find((p) => p.durata_h === ore).pioggia_mm;
const areaDi = (nome) => (nome.match(/'(\w+)'/) || [])[1] || "italy";

let CONFIG = null;
const stato = {
  vista: "guida",
  regione: null, p: 5,                                       // percorso guidato
  regioni: new Set(), stagione: 0, tipi: new Set(), pT: 5,  // modalità tecnica
  mappaT: "aff", esperta: false, eventiEnte: null,
};
let attuale = null;      // {richiesta, risposta}: la soglia mostrata, guidata o tecnica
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

async function tara(richiesta) {
  const mia = ++sequenza;
  try {
    const risposta = await chiedi("api/taratura", richiesta);
    if (mia !== sequenza) return;           // nel frattempo è partita un'altra richiesta
    mostraErrore("errore", "");
    attuale = { richiesta, risposta };
    costoRichiesta = null;
    $("costo").hidden = true;
    esporta();
    abilita();
    stato.vista === "guida" ? guidaRisultato(risposta) : tecnicaRisultato(risposta);
  } catch (e) {
    if (mia === sequenza) mostraErrore("errore", `La soglia non si può calcolare: ${e.message}`);
  }
}

// ---- mappa a tessere ----
const TESS = 92, PASSO = 100, MARG = 10;
function mappa(svg, { scelte, colore, riga2, etichetta }) {
  svg.innerHTML = `<defs><pattern id="righe-${svg.id}" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="var(--surface)" stroke-width="3"/></pattern></defs>`;
  for (const [r, [cx, cy, corto]] of Object.entries(TESSERE)) {
    if (!CONFIG.affidabilita[r]) continue;
    const c = colore(r), sel = scelte.has(r), x = MARG + cx * PASSO, y = MARG + cy * PASSO;
    const ink = c.op > 0.5 ? "#ffffff" : "var(--fg)";
    const g = document.createElementNS(SVG, "g");
    g.setAttribute("class", "tessera"); g.setAttribute("tabindex", "0"); g.setAttribute("role", "button");
    g.setAttribute("aria-pressed", String(sel)); g.setAttribute("aria-label", etichetta(r)); g.dataset.r = r;
    g.innerHTML = `<rect x="${x}" y="${y}" width="${TESS}" height="${TESS}" rx="6" fill="${c.fill}" fill-opacity="${c.op}"/>
      ${c.righe ? `<rect x="${x}" y="${y}" width="${TESS}" height="${TESS}" rx="6" fill="url(#righe-${svg.id})"/>` : ""}
      <rect class="bordo" x="${x + 2}" y="${y + 2}" width="${TESS - 4}" height="${TESS - 4}" rx="5" fill="none" stroke="${sel ? "var(--fg)" : "none"}" stroke-width="${sel ? 5 : 0}"/>
      <text x="${x + TESS / 2}" y="${y + 42}" text-anchor="middle" font-size="22" font-weight="700" fill="${ink}">${corto}</text>
      <text x="${x + TESS / 2}" y="${y + 68}" text-anchor="middle" font-size="16" fill="${ink}">${esc(riga2(r))}</text>`;
    svg.appendChild(g);
  }
}
function suTessera(svg, azione) {
  svg.addEventListener("click", (e) => { const g = e.target.closest(".tessera"); if (g) azione(g.dataset.r, e.shiftKey || e.ctrlKey || e.metaKey); });
  svg.addEventListener("keydown", (e) => {
    const g = e.target.closest(".tessera");
    if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); azione(g.dataset.r, e.shiftKey); }
  });
}
function giudizio(a) {
  if (a.frane < CONFIG.minimo_frane) return { cls: "neutra", breve: "non si può dire" };
  if (a.posizione === "high") return { cls: "alta", breve: "troppo alta qui" };
  if (a.posizione === "low") return { cls: "bassa", breve: "più bassa del necessario" };
  return { cls: "ok", breve: "funziona come previsto" };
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

// ---- percorso guidato ----
function guidaMappa() {
  const r = stato.regione;
  mappa($("mappa-g"), {
    scelte: new Set(r ? [r] : []),
    colore: (x) => ({ fill: "var(--primary)", op: x === r ? 0.85 : 0.14, righe: false }),
    riga2: (x) => intero(CONFIG.affidabilita[x].frane),
    etichetta: (x) => `${x}, ${CONFIG.affidabilita[x].frane} frane nel catalogo`,
  });
}
function guida() {
  guidaMappa();
  if (!stato.regione) {
    $("dove-testo").innerHTML = `<p class="grande">Toccate la vostra regione sulla mappa.</p><p class="nota">Ogni tessera dice quante frane di quella regione sono nel catalogo.</p>`;
    $("passo2").classList.add("spento"); $("passo3").classList.add("spento");
    $("verdetto").innerHTML = `<p class="nota">Prima scegliete la regione.</p>`;
    $("vostra").innerHTML = `<p class="nota">Prima scegliete la regione.</p>`;
    $("vostra-grafico").hidden = true;
    return;
  }
  tara({ regioni: [stato.regione], percentile: stato.p });
}
function guidaRisultato(r) {
  const reg = stato.regione, a = CONFIG.affidabilita[reg], gz = giudizio(a), area = AREA[a.area];
  const naz24 = mmA(r.riferimento, 24), v24 = mmA(r.soglia, 24);
  $("dove-testo").innerHTML = `<p class="grande"><b>${esc(reg)}</b>. Nel catalogo ci sono <b>${intero(a.frane)} frane</b> di questa regione, ognuna con la pioggia che l'ha preceduta.</p>
    <p>La soglia nazionale che vale qui è quella del <b>${area}</b>: chiede <b>${num(naz24, 0)} mm di pioggia in un giorno</b>, o di più se la pioggia è più breve e intensa.</p>
    <p class="nota">Toccate un'altra regione per cambiare.</p>`;
  $("passo2").classList.remove("spento"); $("passo3").classList.remove("spento");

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
    : gz.cls === "bassa" ? `<p><b>Può convenire.</b> Coglierebbe le stesse frane, superandosi meno spesso quando non succede niente.</p>`
    : `<p><b>Non è necessaria.</b> La soglia nazionale va già bene qui; una vostra cambierebbe poco. Potete comunque confrontarle.</p>`;
  const quale = { 1: "molto prudente", 5: "prudente", 10: "meno prudente" }[stato.p];
  $("vostra").innerHTML = `${consiglio}
    <div class="confronto">
      <div class="cifra"><span class="etichetta">Soglia nazionale (${area})</span><b>${num(naz24, 0)} mm</b><span class="nota">in un giorno · non avrebbe riconosciuto ${r.sotto_riferimento.frane} delle ${r.frane} frane</span></div>
      <div class="cifra vostra"><span class="etichetta">Soglia ${esc(di(reg))} (${quale})</span><b>${num(v24, 0)} mm</b><span class="nota">in un giorno · non avrebbe riconosciuto ${r.sotto_soglia.frane} delle ${r.frane} frane</span></div>
    </div>`;
  $("vostra-didascalia").textContent = `Più la pioggia dura, più ne serve in tutto. Linea piena: la soglia ${di(reg)}; tratteggio: quella nazionale.`;
  graficoMm($("grafico-g"), r.soglia, r.riferimento, { tua: reg, naz: `nazionale ${area}` });
  $("vostra-grafico").hidden = false;
}
suTessera($("mappa-g"), (r) => { stato.regione = r; guida(); });
document.querySelectorAll("#perc-g [data-p]").forEach((b) => b.addEventListener("click", () => {
  stato.p = Number(b.dataset.p); premi(b.parentNode, b); guida();
}));
document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => {
  apri($(b.dataset.tab)); $("schede").scrollIntoView({ behavior: "smooth", block: "start" });
}));

// ---- modalità tecnica ----
function tecnicaMappa() {
  mappa($("mappa-t"), {
    scelte: stato.regioni,
    colore: (r) => {
      const a = CONFIG.affidabilita[r];
      if (stato.mappaT === "frane") {
        const top = Math.max(...Object.values(CONFIG.affidabilita).map((x) => x.frane));
        return { fill: "var(--primary)", op: 0.12 + 0.78 * Math.sqrt(a.frane / top), righe: false };
      }
      if (a.frane < CONFIG.minimo_frane) return { fill: "var(--few)", op: 0.35, righe: true };
      return { fill: a.posizione === "high" ? "var(--high)" : a.posizione === "low" ? "var(--low)" : "var(--fit)", op: 0.78, righe: false };
    },
    riga2: (r) => stato.mappaT === "frane" ? intero(CONFIG.affidabilita[r].frane) : `${num(100 * CONFIG.affidabilita[r].quota, 1)} %`,
    etichetta: (r) => `${r}: ${CONFIG.affidabilita[r].frane} frane, ${num(100 * CONFIG.affidabilita[r].quota, 1)} % sotto la T5 nazionale`,
  });
  const L = stato.mappaT === "aff"
    ? [["var(--high)", .78, "Alta (> 5 % sotto)"], ["var(--fit)", .78, "Come attesa"], ["var(--low)", .78, "Bassa (< 5 % sotto)"], ["var(--few)", .35, `n < ${CONFIG.minimo_frane}`]]
    : [["var(--primary)", .2, "Poche frane"], ["var(--primary)", .9, "Molte frane"]];
  $("legenda").innerHTML = L.map(([c, o, t]) => `<span><i style="background:${c};opacity:${o}"></i>${esc(t)}</span>`).join("");
  const sel = [...stato.regioni];
  $("scelta").innerHTML = stato.eventiEnte ? "Frane: <b>quelle dell'ente</b> · <button type=\"button\" class=\"link-btn\" id=\"via-ente\">torna al catalogo</button>"
    : sel.length ? `Scelte: <b>${esc(sel.join(", "))}</b> · <button type="button" class="link-btn" id="tutta">tutta Italia</button>` : "Scelta: <b>tutta Italia</b>";
  const t = $("tutta"); if (t) t.onclick = () => { stato.regioni.clear(); tecnica(); };
  const v = $("via-ente"); if (v) v.onclick = () => { stato.eventiEnte = null; tecnica(); };
}
function tecnica() {
  tecnicaMappa();
  const richiesta = {
    regioni: [...stato.regioni], mesi: STAGIONI[stato.stagione][1], tipi: [...stato.tipi], percentile: stato.pT,
  };
  if (stato.eventiEnte) richiesta.eventi_ente = stato.eventiEnte;
  tara(richiesta);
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
suTessera($("mappa-t"), (r, piu) => {
  stato.eventiEnte = null;
  if (piu) { stato.regioni.has(r) ? stato.regioni.delete(r) : stato.regioni.add(r); }
  else if (stato.regioni.size === 1 && stato.regioni.has(r)) stato.regioni.clear();
  else stato.regioni = new Set([r]);
  if (stato.regioni.size === 1) stato.regione = [...stato.regioni][0];
  tecnica();
});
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
$("m-aff").addEventListener("click", (e) => { stato.mappaT = "aff"; premi(e.target.parentNode, e.target); tecnicaMappa(); });
$("m-frane").addEventListener("click", (e) => { stato.mappaT = "frane"; premi(e.target.parentNode, e.target); tecnicaMappa(); });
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
  if (v === "tecnica" && stato.regione && !stato.regioni.size) stato.regioni = new Set([stato.regione]);
  v === "guida" ? guida() : tecnica();
}
// #tecnico apre la modalità tecnica: un link si può salvare o mandare a un collega.
$("v-guida").addEventListener("click", () => { history.replaceState(null, "", location.pathname); vista("guida"); });
$("v-tecnica").addEventListener("click", () => { history.replaceState(null, "", "#tecnico"); vista("tecnica"); });

async function avvio() {
  CONFIG = await chiedi("api/config");
  if (CONFIG.ente) { $("ente").textContent = CONFIG.ente; document.title = `${CONFIG.ente} · banco di taratura`; }
  $("bollettino").href = CONFIG.bollettino;
  $("fonte").textContent = CONFIG.fonte;
  $("versione").textContent = CONFIG.versione;
  $("relazione-spenta").hidden = CONFIG.relazione;
  const totale = Object.values(CONFIG.affidabilita).reduce((s, a) => s + a.frane, 0);
  $("n-catalogo").textContent = intero(totale);
  if (CONFIG.regione && CONFIG.affidabilita[CONFIG.regione]) stato.regione = CONFIG.regione;
  filtri();
  vista(location.hash === "#tecnico" ? "tecnica" : "guida");
}
avvio().catch((e) => mostraErrore("errore", `La pagina non riesce a leggere la configurazione: ${e.message}`));
