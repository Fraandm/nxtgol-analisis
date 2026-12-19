"use strict";

function renderScenarioLab(summary) {
  const home = summary.teams?.home?.expected?.goals_for;
  const away = summary.teams?.away?.expected?.goals_for;
  if (summary.live || !Number.isFinite(home) || !Number.isFinite(away)) return "";
  const number = (key, label, min, max, value) =>
    `<label>${label}<input type="number" min="${min}" max="${max}" required name="${key}" value="${value}"></label>`;
  const editor = (id, side) => `<fieldset><legend>Configuración ${id}</legend>
    <label>Evento<select name="event"><option value="none">Ninguno</option>
    <option value="red" ${side ? "" : "selected"}>Expulsión</option>
    <option value="injury">Lesión</option><option value="lineup" ${side ? "selected" : ""}>Cambio de once</option></select></label>
    <label>Equipo<select name="side"><option value="0">Local</option><option value="1" ${side ? "selected" : ""}>Visitante</option></select></label>
    ${number("minute","Minuto",0,90,side ? 0 : 45)}
    ${number("impact","Ataque Δ %", -80,80,side ? 10 : -30)}
    ${number("share","Peso 1.ª parte %",20,80,45)}
    ${number("pace","Ritmo %",50,150,100)}
    </fieldset>`;
  return `<details class="scenario-lab" data-home="${home}" data-away="${away}">
    <summary>Laboratorio de escenarios · tiempos y combinadas</summary>
    <p>Modelo auxiliar de Poisson con tiempos independientes, basado en los goles esperados de esta simulación. Los ajustes son hipótesis editables y no se guardan en el cuaderno.</p>
    <div class="scenario-edit">${editor("A",0)}${editor("B",1)}</div>
    <p>El ajuste de ataque se aplica desde el minuto elegido. Una roja también modifica el ataque rival en sentido contrario con la mitad de intensidad. El ritmo afecta a ambos equipos todo el partido.</p>
    <div class="scenario-tools">
    <label>Periodo<select name="period"><option>Partido</option><option>Primer tiempo</option><option>Segundo tiempo</option></select></label>
    <label>Más de<select name="line">${[.5,1.5,2.5,3.5,4.5,5.5].map(x=>`<option value="${x}" ${x===2.5?"selected":""}>${fmt(x,1)} goles</option>`).join("")}</select></label>
    <button type="button" class="primary-button">Comparar</button></div>
    <div class="scenario-output" aria-live="polite"></div></details>`;
}

(() => {
  const labels = ["Referencia","A","B"];
  const effects = {home:"Ataque local −10 %",away:"Ataque visitante −10 %",pace:"Ritmo al 100 %",event:"Sin evento",share:"Peso inicial al 45 %"};
  const cache = new WeakMap();
  function draw(root) {
    const cases = cache.get(root);
    if (!cases) return;
    const index = root.querySelector('[name="period"]').selectedIndex;
    const periods = cases.map(c=>c.periods[index]);
    const row = (title, read) => `<tr><th scope="row">${title}</th>${periods.map((p,i)=>`<td>${read(p,i)}</td>`).join("")}</tr>`;
    const events = ["Local","Empate","Visitante"];
    const selected = root.querySelector('[name="line"] option:checked').textContent;
    root.querySelector(".scenario-output").innerHTML = `<div class="table-wrap"><table class="mae-table">
      <thead><tr><th>Pronóstico del periodo</th>${labels.map(x=>`<th>${x}</th>`).join("")}</tr></thead><tbody>
      ${row("Goles local / visitante",p=>p.rates.map(x=>fmt(x,2)).join(" / "))}
      ${events.map((event,i)=>row(event,p=>pct(p.winner[i],1))).join("")}
      ${[50,80,95].map((level,i)=>row("Intervalo de goles · "+level+" %",p=>p.intervals[i].join(" – "))).join("")}
      ${events.map((event,i)=>row(event+" y más de "+esc(selected),p=>pct(p.combined[i],1))).join("")}
      ${row("Ambos marcan y más de "+esc(selected),p=>pct(p.both,1))}
      </tbody></table></div>
      <h3>Distribución de goles</h3>
      <div class="scenario-bars">${periods[0].distribution.map((_,i)=>{
        const label=i===11?"11+":String(i);
        const tip=periods.map((p,j)=>labels[j]+" · "+pct(p.distribution[i],2)).join(" / ");
        return `<button type="button" data-tooltip-text="${label} goles · ${esc(tip)}" aria-label="${label} goles · ${esc(tip)}">
          <span>${periods.map(p=>`<i style="height:${p.distribution[i]*100}%"></i>`).join("")}</span>${label}</button>`;
      }).join("")}</div><p class="scenario-tip">Pasa el ratón o enfoca una columna para comparar referencia, A y B.</p>
      <h3>Sensibilidad de la victoria local · partido completo</h3>
      <p>Cambio en puntos porcentuales al variar un solo supuesto. Los efectos se ordenan por magnitud.</p>
      <div class="scenario-effects">${cases.map((c,i)=>`<div><strong>${labels[i]}</strong>${c.drivers.filter(([,v])=>Math.abs(v)>=.005).map(([k,v])=>`<p>${effects[k]} <b>${v>0?"+":""}${fmt(v,2)}</b></p>`).join("")}</div>`).join("")}</div>`;
  }
  const requests=new WeakMap();
  async function refresh(root) {
    const out=root.querySelector(".scenario-output");
    const ticket=Symbol();
    requests.set(root,ticket);
    cache.delete(root);
    for(const input of root.querySelectorAll("input")) {
      if(!input.checkValidity()) {out.textContent="Revisa los valores de los escenarios.";input.reportValidity();return;}
    }
    const configs=Array.from(root.querySelectorAll("fieldset"),field=>Object.fromEntries(
      Array.from(field.querySelectorAll("input,select"),el=>[el.name,el.name==="event"?el.value:Number(el.value)])));
    out.textContent="Calculando escenarios…";
    try {
      const body={home:Number(root.dataset.home),away:Number(root.dataset.away),configs,line:Number(root.querySelector('[name="line"]').value)};
      const result=await api("/api/scenarios",{method:"POST",body});
      if(requests.get(root)!==ticket) return;
      cache.set(root,result.cases);
      draw(root);
    } catch(e) {
      if(requests.get(root)===ticket) out.textContent=e.message;
    }
  }
  document.addEventListener("toggle",e=>{
    if(e.target.matches?.(".scenario-lab") && e.target.open && !cache.has(e.target)) refresh(e.target);
  },true);
  document.addEventListener("change",e=>{
    const root=e.target.closest(".scenario-lab");
    if(!root) return;
    if(e.target.name==="period") draw(root);
    else refresh(root);
  });
  document.addEventListener("click",e=>{
    const root=e.target.closest(".scenario-lab");
    if(root && e.target.closest(".scenario-tools button")) refresh(root);
  });
  for(const event of ["pointerover","focusin","click"]) document.addEventListener(event,e=>{
    const btn=e.target.closest(".scenario-bars button");
    if(btn) btn.closest(".scenario-output").querySelector(".scenario-tip").textContent=btn.dataset.tooltipText;
  });
})();
