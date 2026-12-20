"use strict";

const desk = (() => {
  const panels = {interest:"Partidos de interés",compare:"Comparador",games:"Explorador de jornada",trends:"Tendencias"};
  const info = new Map(), picks = new Set();
  const post = (path,body={})=>api("/api/"+path,{method:"POST",body});
  const title = m=>[teamName(m.home_team),teamName(m.away_team)].join(" – ");
  const league = m=>m.tournament?.name||"Sin competición";
  const card = m=>info.get(Number(m.id))||{};
  const probabilities = m=>["home","draw","away"].map(k=>card(m).winner?.[k]??null);
  const rank = (m,key)=>key==="probability"?Math.max(...probabilities(m).map(x=>x??-1)):card(m)[key]??-1;
  const row = m=>[title(m),league(m),...probabilities(m),card(m).confidence,card(m).quality,card(m).totals?.goals,card(m).referee];
  const labels = ["Encuentro","Competición","Local","Empate","Visita","Confianza","Datos","Goles","Árbitro"];
  const formatCell = (x,i)=>i===7?fmt(x):i>=2&&i<=6?pct(x,1):esc(x||"—");
  let prefs={order:Object.keys(panels),hidden:[],pins:[],filters:[],home:false}, running=false, runningDate, errorLog=[];
  let filter={search:"",sort:"probability",min:0,only:false};
  let pendingSave=Promise.resolve();
  function save(changes) {
    const snapshot=structuredClone(changes);
    pendingSave=pendingSave.then(()=>post("layout",snapshot))
      .catch(e=>toast("No se guardó el panel",e.message,"error"));
    return pendingSave;
  }

  function strip(m) {
    const c=card(m);
    if(!c.winner&&!c.form?.some(Boolean)) return "";
    return `<div class="desk-strip">
      <span title="Forma local y visitante, del más reciente al más antiguo">${(c.form||[]).map(v=>`<span>${renderForm(v)}</span>`).join("")}</span>
      ${c.winner?`<span title="Última simulación del motor principal · local, empate y visitante">${probabilities(m).map((v,i)=>`<b>${["1","X","2"][i]} ${pct(v)}</b>`).join("")}</span>`:""}</div>`;
  }

  function radar(comparison) {
    const axes=[["goals_for","Goles"],["xg_for","xG"],["shots","Tiros"],["shots_on_target","A puerta"],["corners","Córneres"],["saves","Paradas"]]
      .map(([key,label])=>({...comparison.find(r=>r.stat===key),label}))
      .filter(r=>Number.isFinite(r.home)&&Number.isFinite(r.away));
    if(axes.length<3) return "";
    const xy=(i,r)=>[160+Math.sin(i*2*Math.PI/axes.length)*r,118-Math.cos(i*2*Math.PI/axes.length)*r];
    const value=(a,s)=>80*a[s]/Math.max(.01,a.home,a.away);
    const poly=fn=>axes.map((a,i)=>xy(i,fn(a)).join(",")).join(" ");
    return `<figure class="desk-radar"><svg role="img" aria-label="Comparación relativa de medias" viewBox="0 0 320 236">
      ${[20,40,60,80].map(r=>`<polygon fill="none" points="${poly(()=>r)}" stroke="var(--border-strong)"/>`).join("")}
      ${["home","away"].map(s=>`<polygon points="${poly(a=>value(a,s))}" stroke="var(--${s})" stroke-width="2" fill="var(--${s})" fill-opacity=".14"/>`).join("")}
      ${axes.map((a,i)=>`<g tabindex="0" data-hint="${esc(a.label)} · Local ${fmt(a.home)} · Visita ${fmt(a.away)}">
        <text x="${xy(i,102)[0]}" y="${xy(i,102)[1]+4}" text-anchor="middle" fill="var(--text)" font-size="11">${esc(a.label)}</text>
        ${["home","away"].map(s=>`<circle cx="${xy(i,value(a,s))[0]}" cy="${xy(i,value(a,s))[1]}" r="5" fill="var(--${s})"/>`).join("")}</g>`).join("")}</svg>
      <figcaption><b style="color:var(--home)">Local</b> · <b style="color:var(--away)">Visita</b> · Máximo de cada eje igual a la mayor media</figcaption></figure>`;
  }

  function confidence(summary) {
    const e=summary.ensemble;
    if(!e?.models) return '<p class="desk-note">Multimodelo sin cobertura para esta fecha o muestra. Se muestra el motor principal.</p>';
    const c=e.context||{};
    const line=(name,p)=>`<tr><th>${esc(name)}</th>${p.map(x=>`<td>${pct(x,1)}</td>`).join("")}</tr>`;
    const impact=Object.entries(c.players||{}).flatMap(([side,ps])=>ps.map(p=>({...p,side}))).filter(p=>Number.isFinite(p.delta)).sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta));
    return `<section class="perf-box"><p class="eyebrow">Candidato · ${esc(e.version)}</p><h2>Pronóstico multimodelo</h2>
      <div class="desk-values">${["home","draw","away"].map((k,i)=>kpiCard(["Local","Empate","Visitante"][i],pct(e.winner[k],1),"","var(--accent)")).join("")}
      ${kpiCard("Confianza",pct(e.confidence,1),e.confidence==null?"Muestra insuficiente":e.calibration_n+" casos de calibración","var(--good)")}
      ${kpiCard("Calidad de datos",pct(e.quality),"Cobertura estimada","var(--accent-2)")}
      ${kpiCard("Coincidencia",e.agreement+" / "+e.models,"Mismo favorito","var(--warn)")}</div>
      <p>La confianza refleja el acierto histórico en este rango. Las probabilidades corresponden al encuentro actual. El cuaderno mantiene el pronóstico principal.</p>
      <details class="forecast-drivers"><summary>Qué influye en el pronóstico</summary>
      <p>Cambio en puntos porcentuales frente a una referencia, sustituyendo un solo grupo cada vez. Los valores positivos favorecen ese resultado. Los efectos pueden solaparse y no se suman.</p>
      <div class="table-wrap"><table class="mae-table"><thead><tr><th>Factor</th><th>Local</th><th>Empate</th><th>Visita</th></tr></thead>
      <tbody>${(e.drivers||[]).map(({label,delta})=>`<tr><th>${esc(label)}</th>${delta.map(v=>`<td>${v>=.00005?"+":""}${fmt(Math.abs(v)<.00005?0:v*100,2)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      <p>Referencia de entrenamiento para la forma, el nivel de los rivales, los días de descanso, la carga y la muestra. Para el resto se iguala el Elo o se omiten las señales de plantilla y clasificación.</p></details>
      <details><summary>Modelos, descanso y alineaciones</summary>
      <div class="table-wrap"><table class="mae-table"><thead><tr><th>Modelo</th><th>Local</th><th>Empate</th><th>Visita</th></tr></thead>
      <tbody>${Object.entries(e.components).map(([k,v])=>line(k,v)).join("")}</tbody></table></div>
      <p>${c.league_model?"Especialista de liga":"Modelo global"} · Diferencia Elo ${fmt(c.elo_gap,0)}</p>
      ${["Local","Visita"].map((v,i)=>`<p>${v} · ${fmt(c.rest?.[i],0)} días de descanso · ${fmt(c.matches_14d?.[i],0)} partidos en 14 días · ${fmt(c.trips_14d?.[i],0)} desplazamientos estimados</p>`).join("")}
      ${impact.length?`<p>Cambio estimado en la probabilidad de ganar al contar con cada jugador, según el valor de plantilla disponible.</p>
      ${impact.map(p=>`<p>${esc(p.name)} · ${p.side==="home"?"Local":"Visita"} ${p.missing?"· Baja":""} · ${fmt(100*p.delta,2)} puntos</p>`).join("")}`:"<p>Sin datos suficientes para cuantificar el efecto individual.</p>"}</details></section>`;
  }

  const interested=m=>prefs.pins.includes(m.id)||teamMatchesFavorite(m);
  function filtered(){
    return state.matches.filter(m=>(!filter.only||interested(m))&&
      (!filter.min||rank(m,filter.sort)>=filter.min/100)&&
      [title(m),league(m),card(m).referee].join(" ").toLocaleLowerCase().includes(filter.search.toLocaleLowerCase()))
      .sort((a,b)=>rank(b,filter.sort)-rank(a,filter.sort));
  }

  const open=m=>`<button class="desk-link" data-game="${Number(m.id)}">${esc(title(m))}</button>`;
  function grid() {
    const matches=filtered();
    if(!matches.length) return "<p>Sin encuentros en esta selección.</p>";
    return `<p>${matches.length} partidos · 1X2 principal · Confianza y datos del candidato.</p>
      <div class="table-wrap"><table class="mae-table"><thead><tr><th>Fijar</th><th>Comparar</th>${labels.map(x=>`<th>${x}</th>`).join("")}</tr></thead>
      <tbody>${matches.map(m=>`<tr><td><button class="desk-link" aria-label="Fijar ${esc(title(m))}" aria-pressed="${prefs.pins.includes(m.id)}" data-pin="${Number(m.id)}">${prefs.pins.includes(m.id)?"★":"☆"}</button></td>
      <td><input type="checkbox" aria-label="Comparar ${esc(title(m))}" data-pick="${Number(m.id)}" ${picks.has(m.id)?"checked":""}></td>
      <td>${open(m)}</td>${row(m).map((v,i)=>i?`<td>${formatCell(v,i)}</td>`:"").join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  function compare(){
    const group=state.matches.filter(m=>picks.has(m.id));
    if(!group.length) return "<p>Marca de dos a cuatro partidos en el explorador para comparar sus pronósticos.</p>";
    const metrics=["Forma local","Forma visitante",...labels.slice(5),"Tiros","Córneres","Faltas","Tarjetas"];
    return `<button class="desk-link desk-clear" data-action="clear-compare">Vaciar comparación</button><div class="desk-cards">${group.map(m=>{
      const forms=[0,1].map(i=>renderForm(card(m).form?.[i])||"—");
      const values=[...forms,...row(m).slice(5).map((v,i)=>formatCell(v,i+5)),...["shots","corners","fouls","cards"].map(k=>fmt(card(m).totals?.[k]))];
      return `<div><div class="desk-card-title">${open(m)}</div><div class="desk-probs" aria-label="Probabilidades 1X2">${probabilities(m).map((v,i)=>`<div><span>${["1 · Local","X · Empate","2 · Visitante"][i]} <strong>${pct(v)}</strong></span><div class="desk-bar" aria-hidden="true"><span style="width:${Number.isFinite(v)?Math.max(0,Math.min(100,v*100)):0}%"></span></div></div>`).join("")}</div><dl>${metrics.map((label,i)=>`<div><dt>${label}</dt><dd>${values[i]}</dd></div>`).join("")}</dl></div>`;
    }).join("")}</div>`;
  }

  function trends() {
    const groups=new Map();
    for(const m of filtered()){
      const group=groups.get(league(m))||[];
      group.push(m);
      groups.set(league(m),group);
    }
    const average=arr=>arr.length?fmt(arr.reduce((s,x)=>s+x,0)/arr.length):"—";
    const lines=Array.from(groups,([key,list])=>{
      const finished=list.filter(m=>isFinished(m)&&Number.isFinite(m.home_score)&&Number.isFinite(m.away_score));
      const goals=finished.map(m=>m.home_score+m.away_score);
      const est=list.map(m=>card(m).totals?.goals).filter(Number.isFinite);
      return `<tr><th>${esc(key)}</th><td>${list.length}</td><td>${average(goals)} (n=${goals.length})</td><td>${average(est)} (n=${est.length})</td></tr>`;
    });
    const refs=new Map(),teams=new Map();
    for(const m of filtered()){
      const c=card(m);
      if(c.referee) refs.set(c.referee,c.cards);
      for(const [i,t] of [m.home_team,m.away_team].entries()) if(c.form?.[i]) teams.set(teamName(t),c.form[i]);
    }
    return `${renderTrendExplorer()}<p>Selección de la jornada · Medias de goles por competición</p><div class="table-wrap"><table class="mae-table"><thead><tr><th>Liga</th><th>Partidos</th><th>Goles finales</th><th>Goles simulados</th></tr></thead><tbody>${lines.join("")}</tbody></table></div>
    <details><summary>Forma reciente · ${teams.size} equipos</summary>${Array.from(teams,([t,f])=>`<p>${esc(t)} ${renderForm(f)}</p>`).join("")}</details>
    <details><summary>Tarjetas por partido · ${refs.size} árbitros</summary>${Array.from(refs,([name,n])=>`<p>${esc(name)} · ${fmt(n)}</p>`).join("")}</details>`;
  }

  function games(){
    return `<div class="desk-controls"><input id="deskSearch" aria-label="Equipo, liga o árbitro" placeholder="Equipo, liga o árbitro" value="${esc(filter.search)}">
    <label class="select-field">Orden<select id="deskSort">${Object.entries({probability:"Probabilidad máxima",confidence:"Confianza",quality:"Calidad de datos"}).map(([k,v])=>`<option value="${k}" ${filter.sort===k?"selected":""}>${v}</option>`).join("")}</select></label>
    <label>Mín. % <input id="deskMin" type="number" min="0" max="100" value="${Number(filter.min)}"></label>
    <label><input id="deskOnly" type="checkbox" ${filter.only?"checked":""}> De interés</label>
    <button class="soft-button" data-action="save">Guardar filtro</button>
    <button class="soft-button" data-action="reset">Restablecer</button>
    <button class="soft-button" data-action="pdf">PDF</button><button class="soft-button" data-action="xlsx">Excel</button></div>
    <div class="desk-controls">${prefs.filters.map((f,i)=>`<span><button class="desk-link" data-filter="${i}">${esc(f.search||"Todos")} · ${({quality:"Datos",confidence:"Confianza",probability:"Prob."})[f.sort]} ≥ ${Number(f.min)}% ${f.only?"★":""}</button> <button class="desk-link" aria-label="Eliminar filtro" data-remove="${i}">×</button></span>`).join("")}</div>
    <div id="deskGrid">${grid()}</div>`;
  }

  function interest(){
    const matches=state.matches.filter(interested);
    return matches.length?`<div class="desk-cards">${matches.map(m=>`<div><p>${esc(matchTimeLabel(m))} · ${esc(league(m))}</p>${open(m)}${strip(m)}</div>`).join("")}</div>`:
      '<p>Fija un encuentro con ☆ en el explorador o marca un equipo favorito en Partidos para seguirlo aquí.</p>';
  }

  function render(){
    if(state.activeView==="radar") return radarPanel.draw();
    if(state.activeView!=="desk") return;
    $("#deskDay").textContent=state.date+" · "+state.matches.length+" partidos";
    $("#deskSummary").textContent=(desk.offline?"Datos guardados sin conexión. ":"")+"El análisis incluye todos los partidos cargados de la fecha, incluso los ocultos por filtros del panel.";
    $("#deskBatch").disabled=!running&&(!state.matches.length||state.loadingDay||state.loadingRest||desk.offline);
    $("#deskBatch").textContent=running?"Cancelar pendientes":"Analizar jornada";
    $("#deskOptions").innerHTML=`<label><input type="checkbox" id="deskHome" ${prefs.home?"checked":""}> Abrir Mi jornada al iniciar</label>${prefs.order.map((k,i)=>`<div><label><input type="checkbox" data-panel="${k}" ${prefs.hidden.includes(k)?"":"checked"}> ${panels[k]}</label>
      <button class="desk-link" aria-label="Subir ${panels[k]}" data-up="${i}" ${i?"":"disabled"}>↑</button>
      <button class="desk-link" aria-label="Bajar ${panels[k]}" data-down="${i}" ${i===prefs.order.length-1?"disabled":""}>↓</button></div>`).join("")}`;
    $("#deskPanels").innerHTML=prefs.order.filter(k=>!prefs.hidden.includes(k)).map(k=>`<article class="perf-box"><h2>${panels[k]}</h2><div id="desk-${k}">${({interest,compare,games,trends})[k]()}</div></article>`).join("");
  }

  function update(analysis,summary,saved){
    if(!analysis?.match) return;
    const id=Number(analysis.match.id), e=summary?.ensemble;
    info.set(id,{...info.get(id),form:[analysis.teams?.home?.form,analysis.teams?.away?.form],
      referee:analysis.referee?.name,cards:analysis.referee?.cards_per_match,
      ...(saved || (summary?{winner:summary.probabilities?.winner,totals:summary.totals?.mean,
        over25:summary.probabilities?.over_under?.goals?.["2.5"]?.over,
        candidate:e?.models?e.winner:null,agreement:e?.agreement,models:e?.models,
        confidence:e?.confidence,quality:e?.models?e.quality:null}:{}))});
    renderMatches();render();
  }

  let hydrated = 0;
  async function preloadFavorites(){
    const token=state.dayToken;
    const ids=state.matches.filter(m=>teamMatchesFavorite(m)).map(m=>m.id);
    if(!ids.length) return;
    try {
      const cards=await post("cards",{ids});
      if(token!==state.dayToken || hydrated===token) return;
      for(const [id,c] of Object.entries(cards)) info.set(Number(id),c);
      renderMatches(); render();
    } catch(e){console.warn(e)}
  }

  async function fetchCards(){
    const token=state.dayToken;
    for(const id of picks) if(!state.matchesById.has(id)) picks.delete(id);
    const ids=state.matches.map(m=>m.id);
    if(desk.offline) setStatus("Sin conexión · Jornada almacenada localmente");
    if(ids.length){
      try{
        const cards=await post("cards",{ids});
        if(token!==state.dayToken) return;
        hydrated=token;
        info.clear();
        for(const [id,c] of Object.entries(cards)) info.set(Number(id),c);
        renderMatches();
      }catch(e){console.warn(e)}
    }
    continuity.changed();
    render();
  }

  async function batch(){
    if(running){await post("batch/cancel");return}
    running=true;
    runningDate=state.date;
    render();
    const status=$("#deskProgress");
    status.textContent="Preparando jornada…";
    try{
      const {job}=await post("jobs/batch",{ids:state.matches.map(m=>m.id)});
      for(;;){
        const next=await api("/api/jobs/"+job.id);
        status.textContent=runningDate+" · "+next.progress.message;
        if(next.status==="error") throw Error(next.error);
        if(next.status==="done"){
          const {items,errors,cancelled}=next.result;
          if(runningDate===state.date) for(const [id,c] of Object.entries(items)) info.set(Number(id),c);
          errorLog=Object.entries(errors);
          status.innerHTML=`${esc(runningDate)} · ${cancelled?"Detenido":"Finalizado"} · ${Object.keys(items).length} analizados · ${errorLog.length} errores${errorLog.length?`<details><summary>Ver incidencias</summary>${errorLog.map(([id,msg])=>`<p>${esc(id)} · ${esc(msg)}</p>`).join("")}</details>`:""}`;
          renderMatches();break;
        }
        await sleep(1400);
      }
    }catch(e){status.textContent=e.message}
    finally{running=false;render()}
  }

  async function start(){
    bind();
    const params=new URLSearchParams(location.search), target=params.get("panel") ||
      (params.has("preview") && params.get("start")==="radar" ? "radar" : null);
    const pending=api("/api/layout").catch(()=>({}));
    if(/^\d{4}-\d{2}-\d{2}$/.test(params.get("day"))) {state.date=params.get("day");updateDayCaption()}
    const loading=loadDay();
    const stored=await pending;
    const order=stored?.order;
    if(Array.isArray(order)&&order.length===4&&new Set(order).size===4&&order.every(k=>Object.hasOwn(panels,k))) prefs.order=order;
    for(const key of ["pins","filters","hidden"]) if(Array.isArray(stored[key])) prefs[key]=stored[key];
    for(const key of ["compact","home"]) if(typeof stored[key]==="boolean") prefs[key]=stored[key];
    prefs.alerts=stored.alerts||{};
    const threshold=$("#liveThreshold");
    if(threshold){
      if(Array.from(threshold.options).some(o=>o.value===String(stored.liveThreshold))) {
        threshold.value=String(stored.liveThreshold);
      }
      threshold.addEventListener("change",()=>save({liveThreshold:Number(threshold.value)}));
    }
    if(typeof prefs.compact==="boolean"){
      document.body.classList.toggle("compact-list",prefs.compact);
      $("#density").setAttribute("aria-pressed",prefs.compact);
    }
    $("#density").addEventListener("click",()=>{
      prefs.compact=document.body.classList.contains("compact-list");
      save({compact:prefs.compact});
    });
    for(const el of $$(".live-focus input[type=checkbox]")){
      if(typeof prefs.alerts?.[el.value]==="boolean") el.checked=prefs.alerts[el.value];
      el.addEventListener("change",()=>{
        prefs.alerts={...prefs.alerts,[el.value]:el.checked};
        save({alerts:{[el.value]:el.checked}});
      });
    }
    const view=$$(".nav-item").find(b=>b.dataset.view===target)?.dataset.view;
    if(view||prefs.home||(!target&&params.has("preview")&&stored.home==null)) setView(view||"desk");
    await loading;
    if(target==="matches"&&params.get("id")) {
      const id=Number(params.get("id"));
      if(state.matchesById.has(id)) selectMatch(id);
      else await openMatchById(id);
    }
  }

  function bind(){
    $("#detach").onclick=()=>{
      const query=new URLSearchParams({panel:state.activeView,day:state.date});
      if(state.activeView==="matches"&&state.selectedId) query.set("id",state.selectedId);
      window.open("/?"+query,"_blank",`popup,width=1160,height=820,left=${window.screenX+24},top=${window.screenY+30}`);
    };
    $("#deskBatch").onclick=()=>batch().catch(e=>toast("Jornada",e.message,"error"));
    $("#deskEdit").onclick=()=>$("#deskOptions").hidden=!$("#deskOptions").hidden;
    $("#view-desk").oninput=e=>{
      if(!["deskSearch","deskMin","deskSort","deskOnly"].includes(e.target.id)) return;
      filter={search:$("#deskSearch").value,sort:$("#deskSort").value,min:Math.max(0,Math.min(100,Number($("#deskMin").value))),only:$("#deskOnly").checked};
      $("#deskGrid").innerHTML=grid();
      if($("#desk-trends")) $("#desk-trends").innerHTML=trends();
    };
    $("#view-desk").onchange=e=>{
      const el=e.target, {pick,panel}=el.dataset;
      if(pick){
        if(el.checked&&picks.size>=4){el.checked=false;toast("Comparador","Selecciona hasta cuatro encuentros.");return}
        if(el.checked) picks.add(+pick);else picks.delete(+pick);
        if($("#desk-compare")) $("#desk-compare").innerHTML=compare();
        return;
      }
      if(panel) prefs.hidden=el.checked?prefs.hidden.filter(k=>k!==panel):[...prefs.hidden,panel];
      else if(el.id==="deskHome") prefs.home=el.checked;
      else return;
      save(panel?{hidden:prefs.hidden}:{home:prefs.home});render();
    };
    $("#deskPanels").addEventListener("click",click);
    $("#deskOptions").addEventListener("click",click);
    const tip=document.createElement("div");
    tip.className="desk-tooltip";tip.hidden=true;document.body.append(tip);
    const show=e=>{
      const el=e.target.closest("[data-hint]");
      if(!el){tip.hidden=true;return}
      tip.textContent=el.dataset.hint;
      const r=el.getBoundingClientRect();
      tip.style.left=Math.max(6,Math.min(innerWidth-280,r.left))+"px";
      tip.style.top=Math.max(6,r.top-38)+"px";
      tip.hidden=false;
    };
    document.addEventListener("pointerover",show);
    document.addEventListener("focusin",show);
    document.addEventListener("scroll",()=>tip.hidden=true,true);
  }

  async function click(e){
    const button=e.target.closest("button");if(!button)return;
    const {up,down,action,game,pin,filter:index,remove}=button.dataset;
    if(action==="clear-compare"){picks.clear();if($("#desk-compare")) $("#desk-compare").innerHTML=compare();if($("#deskGrid")) $("#deskGrid").innerHTML=grid();return}
    if(game){setView("matches");selectMatch(+game);return}
    if(pin) prefs.pins=prefs.pins.includes(+pin)?prefs.pins.filter(x=>x!==+pin):[...prefs.pins,+pin];
    else if(up!=null||down!=null){
      const i=Number(up??down), j=i+(up!=null?-1:1);
      [prefs.order[i],prefs.order[j]]=[prefs.order[j],prefs.order[i]];
    }else if(action==="save") prefs.filters.push({...filter});
    else if(remove!=null) prefs.filters.splice(+remove,1);
    else if(index!=null) {filter={...prefs.filters[index]};render();return}
    else if(action==="reset"){filter={search:"",sort:"probability",min:0,only:false};render();return}
    else if(["pdf","xlsx"].includes(action)){
      try {
        const res=await fetch("/api/report",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({rows:filtered().map(row),day:state.date,format:action})});
        if(!res.ok) throw Error((await res.json()).error);
        downloadBlob(await res.blob(),"NxtGol-"+state.date+"."+action);
      }catch(err){toast("Informe",err.message,"error")}
      return;
    }else return;
    save(pin?{pins:prefs.pins}:up!=null||down!=null?{order:prefs.order}:{filters:prefs.filters});
    render();
  }

  return {start,card,preloadFavorites,fetchCards,render,update,confidence,radar,strip,offline:false};
})();
