// La pagina «Come funziona»: il testo è fisso, i numeri vengono dall'API del banco, così non
// possono andare fuori sincronia con i calcoli.
"use strict";

const AREA = { northern: "Nord", central: "Centro", southern: "Sud", italy: "Italia" };
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const num = (x, c = 1) => x.toLocaleString("it-IT", { maximumFractionDigits: c, minimumFractionDigits: c });
const intero = (x) => x.toLocaleString("it-IT", { useGrouping: true });

function giudizio(a, minimo) {
  if (a.frane < minimo) return ["neutra", "poche frane: non si può dire"];
  if (a.posizione === "high") return ["alta", "soglia nazionale troppo alta"];
  if (a.posizione === "low") return ["bassa", "più prudente del necessario"];
  return ["ok", "va bene"];
}

async function avvio() {
  const r = await fetch("api/config");
  if (!r.ok) throw new Error(`errore ${r.status}`);
  const c = await r.json();
  try {
    const frane = await (await fetch("data/frane.json")).json();
    document.querySelectorAll('[data-n="punti"]').forEach((e) => { e.textContent = intero(frane.frane.length); });
  } catch { /* il numero nel testo resta quello scritto */ }
  if (c.ente) { $("ente").textContent = c.ente; document.title = `Come funziona · ${c.ente}`; }
  $("bollettino").href = c.bollettino;
  $("versione").textContent = c.versione;

  const regioni = Object.entries(c.affidabilita).sort(([a], [b]) => a.localeCompare(b, "it"));
  const totale = regioni.reduce((s, [, a]) => s + a.frane, 0);
  document.querySelectorAll('[data-n="totale"]').forEach((e) => { e.textContent = intero(totale); });
  document.querySelectorAll('[data-n="minimo"]').forEach((e) => { e.textContent = intero(c.minimo_frane); });

  // L'esempio della sezione 4: la soglia del Nord.
  const nord = c.nazionali.northern, mm24 = nord.pioggia.find((p) => p.durata_h === 24).pioggia_mm;
  const valori = { "northern.alpha": num(nord.alpha, 2), "northern.beta": num(nord.beta, 3), "northern.24": num(mm24, 1), "northern.i24": num(mm24 / 24, 2) };
  document.querySelectorAll("[data-soglia]").forEach((e) => { e.textContent = valori[e.dataset.soglia]; });

  $("tabella-frane").tBodies[0].innerHTML = regioni.map(([nome, a]) =>
    `<tr><th scope="row">${esc(nome)}</th><td>${AREA[a.area]}</td><td class="num">${intero(a.frane)}</td></tr>`).join("")
    + `<tr class="totale"><th scope="row">Italia</th><td></td><td class="num">${intero(totale)}</td></tr>`;

  $("aree").innerHTML = ["northern", "central", "southern"].map((k) =>
    `<li><b>${AREA[k]}</b>: ${esc((c.macroregioni[k] || []).join(", "))}</li>`).join("");

  $("tabella-nazionali").tBodies[0].innerHTML = ["northern", "central", "southern", "italy"].map((k) => {
    const s = c.nazionali[k];
    return `<tr><th scope="row">${AREA[k]}</th><td class="num">${num(s.alpha, 2)}</td><td class="num">${num(s.beta, 3)}</td>`
      + s.pioggia.map((p) => `<td class="num">${num(p.pioggia_mm, 1)}</td>`).join("") + "</tr>";
  }).join("");

  $("tabella-regioni").tBodies[0].innerHTML = regioni.map(([nome, a]) => {
    const [cls, testo] = giudizio(a, c.minimo_frane);
    return `<tr><th scope="row">${esc(nome)}</th><td>${AREA[a.area]}</td><td class="num">${intero(a.frane)}</td>`
      + `<td class="num">${intero(a.sotto)}</td><td class="num">${num(100 * a.quota, 1)} %</td>`
      + `<td class="num">${num(100 * a.da, 1)}–${num(100 * a.a, 1)} %</td>`
      + `<td class="num">${num(a.durate_h[0], 0)}–${num(a.durate_h[1], 0)}</td>`
      + `<td><span class="esito ${cls}">${esc(testo)}</span></td></tr>`;
  }).join("");
}
avvio().catch((e) => {
  document.querySelectorAll("tbody").forEach((t) => { t.innerHTML = `<tr><td class="nota">I numeri non si caricano (${esc(e.message)}).</td></tr>`; });
});
