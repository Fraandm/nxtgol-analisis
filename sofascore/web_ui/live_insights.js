"use strict";
document.addEventListener("DOMContentLoaded", () => {
  const grid = $("#liveGrid");
  if (!grid) return;
  const panel = document.createElement("section");
  panel.className = "panel live-focus";
  grid.before(panel);
  panel.innerHTML = `<h2>Seguimiento minuto a minuto</h2>
    <div class="lf-tools"><label class="select-field"><select aria-label="Partido en seguimiento"></select></label>
    <strong>Alertas del partido</strong>
    <label><input type="checkbox" value="goal"> Goles</label>
    <label><input type="checkbox" value="red"> Expulsiones</label>
    <label><input type="checkbox" value="shift"> Cambios de tendencia</label>
    <label class="select-field lf-threshold">Umbral de cambio
      <select id="liveThreshold">
        <option value="5">5 puntos porcentuales</option>
        <option value="10" selected>10 puntos porcentuales</option>
        <option value="15">15 puntos porcentuales</option>
        <option value="20">20 puntos porcentuales</option>
        <option value="25">25 puntos porcentuales</option>
      </select>
    </label></div>
    <div class="lf-body"></div><p role="status"></p>`;
  const select = panel.querySelector("select"), body = panel.querySelector(".lf-body");
  const status = panel.querySelector("[role=status]");
  const threshold = panel.querySelector("#liveThreshold");
  const flags = {};
  panel.querySelectorAll("input").forEach(el => {
    flags[el.value] = el;
    el.checked=true;
    try { el.checked = localStorage.getItem("live-alert-"+el.value) !== "off"; } catch {}
    el.onchange = () => {
      try { localStorage.setItem("live-alert-"+el.value, el.checked ? "on":"off"); } catch {}
    };
  });
  let previous, generation = 0, busy = false;
  function list() {
    const matches = mergeMatches(state.matches, Object.values(state.liveExtras || {})).filter(isLive);
    const id = select.value;
    select.replaceChildren(new Option(matches.length ? "Selecciona un partido en vivo":"Sin partidos en vivo", ""));
    for (const m of matches) select.add(new Option(teamFullName(m.home_team)+" – "+teamFullName(m.away_team),m.id));
    if (matches.some(m=>String(m.id)===id)) select.value=id;
    else if (id) reset();
  }
  function render({points, baseline}) {
    const last = points.at(-1), name = select.selectedOptions[0].text;
    if (previous) {
      const notices = [];
      if (flags.goal.checked && last.score.some((n,i)=>n>previous.score[i])) notices.push("Gol");
      if (flags.red.checked && last.reds.some((n,i)=>n!=null && n>(previous.reds[i]??0))) notices.push("Expulsión");
      const limit = Number(threshold.value || "10") / 100;
      const isAboveThreshold = point => point.window > 0 && Number.isFinite(point.shift)
        && point.shift + Number.EPSILON >= limit;
      if (flags.shift.checked && isAboveThreshold(last) && !isAboveThreshold(previous)) {
        notices.push("Cambio de tendencia");
      }
      if (notices.length) toast(notices.join(" · "), name+" · "+last.score.join("–"));
    }
    previous=last;
    const series=["Local","Empate","Visitante"], colors=["var(--accent)","var(--warn)","var(--good)"];
    const x=r=>14+470*r.minute/Math.max(90,last.minute), y=v=>12+120*(1-v);
    const value=v=>v==null?"—":fmt(v,1);
    body.innerHTML=`<div class="lf-columns"><div>
      <h3>${last.minute}′ · ${last.score.join(" – ")} · Rojas ${last.reds.map(v=>v??"—").join(" / ")}</h3>
      <svg viewBox="0 0 500 152" role="img" aria-label="Probabilidades 1X2 desde el inicio del seguimiento">
        <path d="M14 12H484M14 72H484M14 132H484" stroke="var(--border-strong)" stroke-dasharray="4"/>
        ${series.map((label,i)=>`<g fill="${colors[i]}"><polyline stroke="${colors[i]}" stroke-width="2" fill="none" points="${points.map(r=>x(r)+","+y(r.p[i])).join(" ")}"/>
          ${points.map(r=>`<circle cx="${x(r)}" cy="${y(r.p[i])}" r="3"><title>${r.minute}′ · ${label} ${pct(r.p[i],1)}</title></circle>`).join("")}</g>`).join("")}
        ${[0,45,90].map(m=>`<text x="${x({minute:m})}" y="149" text-anchor="middle" fill="var(--muted)" font-size="11">${m}′</text>`).join("")}
      </svg>
      <p>${series.map((s,i)=>`<strong style="color:${colors[i]}">${s} ${pct(last.p[i],1)}</strong>`).join(" · ")}</p>
      <p>Previa 1X2 · ${baseline.p?.map(v=>pct(v,1)).join(" / ") || "Sin pronóstico previo"}</p>
      </div><div class="table-wrap"><table class="mae-table"><thead><tr><th>Total</th><th>Previa</th><th>Ahora</th><th>Proyección</th></tr></thead><tbody>
        ${Object.entries({shots:"Remates",corners:"Córneres",fouls:"Faltas"}).map(([k,label])=>`<tr><th>${label}</th><td>${value(baseline.totals?.[k])}</td><td>${last.totals[k]??"—"}</td><td>${value(last.projected[k])}</td></tr>`).join("")}
      </tbody></table>
      <p>Ritmo ofensivo · ${last.totals.shots!=null && last.minute ? value(last.totals.shots*10/last.minute)+" remates / 10 min":"—"}</p>
      <p>Presión local / visitante · ${last.pressure ? last.pressure.map(value).join(" / ")+" (últimos "+last.window+" min)":"Esperando datos consecutivos"}</p>
      <p>Mayor variación 1X2 · ${last.window ? fmt(100*last.shift,1)+" puntos en "+last.window+" min":"—"}</p></div></div>
      <details><summary>Cómo se calcula</summary><p>Estimación Poisson experimental a 90 minutos con marcador actual, expulsiones disponibles y presión (remates más medio punto por córner por cada diez minutos). Sin previa se usan fuerzas iguales y 2,5 goles. La proyección combina el ritmo y la actividad reciente con 30 minutos de referencia. Si falta la previa, usa la media de 2.453 encuentros históricos (26,0 remates, 9,6 córneres y 23,4 faltas por partido). El gráfico recoge muestras mientras esta vista está abierta.</p></details>`;
  }
  async function refresh() {
    if (busy || !select.value || state.activeView!=="live") return;
    const g=generation;
    busy=true;
    try {
      const result=await api("/api/live-insights?id="+encodeURIComponent(select.value));
      if (g!==generation) return;
      if (result.ended) {status.textContent="Fuera de juego en directo."; return;}
      render(result);
      status.textContent="Última lectura · "+new Date().toLocaleTimeString("es-ES");
    } catch {
      if (g===generation) status.textContent="Datos temporalmente no disponibles. Se volverá a intentar.";
    } finally {if(g===generation) busy=false;}
  }
  function reset() {
    generation++;
    busy=false;
    previous=null;
    body.replaceChildren();
    status.textContent=select.value?"Actualizando…":"Elige un partido para seguir su evolución y recibir alertas en esta vista.";
    refresh();
  }
  select.onchange=reset;
  new MutationObserver(list).observe(grid,{childList:true});
  setInterval(refresh,25000);
  reset();
});
