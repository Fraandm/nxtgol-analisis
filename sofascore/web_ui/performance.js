"use strict";

const performancePanel = (() => {
  const stats = {goals:"Goles", shots:"Tiros", shots_on_target:"A puerta", fouls:"Faltas", corners:"Córneres", cards:"Tarjetas", saves:"Paradas"};
  const leagues = {"usa.usl.1":"USL Championship","arg.2":"Primera Nacional argentina","aus.w.1":"Liga femenina australiana","esp.2":"Segunda española","fra.2":"Segunda francesa","ita.2":"Segunda italiana"};
  const mean = xs => xs.reduce((a,b)=>a+b,0)/xs.length;
  const cards = entries => `<div class="perf-kpis">${entries.map(([name,value,note],i)=>
    kpiCard(name,value,note,["var(--accent)","var(--good)","var(--accent-2)","var(--warn)"][i])).join("")}</div>`;
  const box = (title,body) => `<article class="perf-box"><h2>${title}</h2>${body}</article>`;
  const table = (headers,rows) => `<div class="table-wrap"><table class="mae-table"><thead><tr>${headers.map(x=>`<th>${esc(x)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row=>`<tr>${row.map(x=>`<td>${esc(x)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const bar = (name,value,reference) => `<div class="perf-bar"><div>${esc(name)}<b>${pct(value,1)}</b></div>
    <div class="perf-track"><i style="width:${value*100}%"></i>${reference==null?"":`<span title="${pct(reference,1)}" style="left:${reference*100}%"></span>`}</div></div>`;
  let data, archive, monthGroups, historical=false, request=0, monthlyStat="goals";

  function errorSummary(rows,key) {
    const diffs=rows.filter(r=>Number.isFinite(r.predicted[key])&&Number.isFinite(r.actual[key]))
      .map(r=>r.predicted[key]-r.actual[key]);
    if(!diffs.length) return [0,"—","—","—"];
    const bias=mean(diffs);
    return [diffs.length,fmt(mean(diffs.map(Math.abs)),2),fmt(bias,2),
      diffs.length<2?"—":fmt(mean(diffs.map(x=>(x-bias)**2)),4)];
  }

  function monthlyErrors(periods) {
    return table(["Mes UTC","Partidos","Error absoluto medio","Sesgo","Varianza"],
      Array.from(periods,([period,rows])=>[period,...errorSummary(rows,monthlyStat)]));
  }

  // training/routes_20261217.json, grupos por competición y total.
  function retrospective() {
    const {stable,preview,base,n} = archive.all;
    return cards([
      ["Partidos",n,"6 competiciones · ESPN"],
      ["Experimental",pct(preview.outcome[0],2),preview.correct+" aciertos"],
      ["Estable 2.1.2",pct(stable.outcome[0],2),stable.correct+" aciertos"],
      ["Diferencia","+"+fmt((preview.outcome[0]-stable.outcome[0])*100,2),"puntos frente a la estable"]
    ])+`<div class="perf-grid">${box("Acierto por competición",
      "<p>La barra indica el experimental y la marca vertical indica la versión 2.1.2.</p>"+
      Object.entries(leagues).map(([id,label])=>{
        const row=archive[id];
        return bar(label+" · "+row.n,row.preview.outcome[0],row.stable.outcome[0]);
      }).join(""))}
      <div>${box("Calidad de las probabilidades",
        table(["Motor","Acierto","Brier","ECE"],[stable,base,preview].map((m,i)=>
          [["2.1.2","Base","Experimental"][i],pct(m.outcome[0],2),fmt(m.outcome[1],4),pct(m.outcome[3],2)]))+
        "<p>Un Brier menor indica mejores probabilidades. El ECE mide el error de calibración medio.</p>")}
      ${box("Error del experimental",table(["Total","Partidos","Error absoluto medio","Varianza"],
        Object.entries(stats).filter(([k])=>preview[k]).map(([k,label])=>[label,preview[k][0],fmt(preview[k][2]),fmt(preview[k][3])])))}</div></div>
      ${box("Cómo interpretar la prueba","<p>Partidos finalizados hasta el 16 de diciembre de 2026. La mayor parte de la mejora procede de Argentina. En los otros 359 encuentros, el acierto pasó del 49,30 % al 50,42 %. El experimental usa la alternativa cuando está disponible y la base en el resto. Esta prueba histórica no mide tus pronósticos futuros.</p>")}`;
  }

  function evaluate(row,key="p") {
    const sum=row[key].reduce((a,b)=>a+b,0);
    const p=row[key].map(x=>x/sum);
    const actual=1+Math.sign(row.score[1]-row.score[0]);
    const confidence=Math.max(...p), pick=p.indexOf(confidence);
    return {...row,confidence,pick,hit:Number(pick===actual),
      loss:-Math.log(Math.max(1e-15,p[actual])),
      brier:p.reduce((s,x,i)=>s+(x-Number(i===actual))**2,0)};
  }

  function metrics(rows) {
    return {total:rows.length,correct:rows.reduce((s,r)=>s+r.hit,0),accuracy:mean(rows.map(r=>r.hit)),
      brier:mean(rows.map(r=>r.brier)),log_loss:mean(rows.map(r=>r.loss))};
  }

  function trend(rows) {
    const points=rows.map((r,i)=>{
      const rate=metrics(rows.slice(Math.max(0,i-9),i+1)).accuracy;
      return [10+480*i/Math.max(1,rows.length-1),155-145*rate,rate];
    });
    return `<svg class="perf-trend" viewBox="0 0 500 166" role="img" aria-label="Evolución del acierto móvil">
      <path d="M10 10H490M10 82H490M10 155H490" stroke="var(--border-strong)" stroke-dasharray="4"/>
      <polyline fill="none" stroke="var(--accent)" stroke-width="3" points="${points.map(([x,y])=>[x,y].join(",")).join(" ")}"/>
      ${points.map(([x,y,v],i)=>`<circle cx="${x}" cy="${y}" r="4" fill="var(--accent)"><title>${date(rows[i])} · ${pct(v,1)}</title></circle>`).join("")}</svg>
      <p>${date(rows[0])} → ${date(rows.at(-1))} · Media móvil de hasta 10 partidos, de 0 a 100 %.</p>`;
  }

  const date = r=>new Date(r.kickoff*1000).toLocaleDateString("es-ES");
  const match = r=>r.teams.every(Boolean)?r.teams.join(" – "):"Partido "+r.id;
  const versionName=v=>(v.role==="candidate"?"Candidato · ":"Base · ")+v.version;
  function project(row,version) {
    const versions=row.versions||[];
    const choice=versions.find(v=>version?versionName(v)===version:v.role==="base"&&v.created===row.created);
    if(!choice) return !version||version==="Base · "+row.version?row:null;
    return {...row,p:choice.p,markets:choice.markets||{},predicted:choice.predicted||{},
      alt:choice.role==="base"&&choice.created===row.created?row.alt:null};
  }

  function reliability(rows,which) {
    const bins=Array.from({length:10},()=>[]);
    for(const r of rows) {
      const probability=which===-1?r.confidence:r.p[which]/r.p.reduce((a,b)=>a+b,0);
      const observed=which===-1?r.hit:Number(which===1+Math.sign(r.score[1]-r.score[0]));
      bins[Math.min(9,Math.floor(probability*10))].push([probability,observed]);
    }
    const points=bins.filter(b=>b.length).map(b=>[mean(b.map(x=>x[0])),mean(b.map(x=>x[1])),b.length]);
    const ece=points.reduce((sum,[p,o,n])=>sum+n*Math.abs(p-o),0)/rows.length;
    const xy=([p,o])=>[30+p*240,175-o*150];
    return `<details class="perf-calibration" ${which===-1?"open":""}>
      <summary>${["Favorito","Local","Empate","Visitante"][which+1]} · ECE ${pct(ece,2)}</summary>
      <svg viewBox="0 0 300 208" role="img" aria-label="Frecuencia observada según probabilidad prevista">
      <path d="M30 25V175H270M30 100H270M150 25V175" stroke="var(--border)" fill="none"/>
      <path d="M30 175L270 25" stroke="var(--muted)" stroke-dasharray="4"/>
      <text x="4" y="28">100</text><text x="10" y="104">50</text><text x="16" y="178">0</text>
      <text x="28" y="191">0</text><text x="145" y="191">50</text><text x="255" y="191">100 %</text>
      <polyline points="${points.map(xy).join(" ")}" stroke="var(--accent)" stroke-width="2" fill="none"/>
      ${points.map(pt=>`<circle cx="${xy(pt)[0]}" cy="${xy(pt)[1]}" r="4" fill="var(--accent)"><title>${pct(pt[0],1)} previsto · ${pct(pt[1],1)} observado · n = ${pt[2]}</title></circle>`).join("")}</svg>
      ${table(["Previsto","Observado","Partidos"],points.map(([p,o,n])=>[pct(p,1),pct(o,1),n]))}</details>`;
  }

  function diagnostic(rows) {
    const labels=["Local","Empate","Visitante"];
    const matrix=labels.map((name,i)=>{
      const subset=rows.filter(r=>r.pick===i);
      return [name,...labels.map((_,k)=>subset.filter(r=>1+Math.sign(r.score[1]-r.score[0])===k).length),
        subset.length?pct(mean(subset.map(r=>r.confidence))-metrics(subset).accuracy,1):"—"];
    });
    const byPeriod=new Map();
    for(const r of rows) {
      const period=new Date(r.kickoff*1000).toISOString().slice(0,7);
      if(!byPeriod.has(period)) byPeriod.set(period,[]);
      byPeriod.get(period).push(r);
    }
    const variance=xs=>{
      if(xs.length<2) return "—";
      const avg=mean(xs);
      return fmt(mean(xs.map(x=>(x-avg)**2)),4);
    };
    const trendRows=Array.from(byPeriod,([period,set])=>[period,set.length,pct(metrics(set).accuracy,1),
      fmt(metrics(set).brier,4),variance(set.map(r=>r.brier))]);
    monthGroups=byPeriod;
    return `<div class="perf-grid">${box("Curvas de calibración",
      "<p>La diagonal marca una calibración ideal. Cada punto compara la probabilidad prevista (horizontal) con la frecuencia real (vertical). ECE es el error absoluto medio ponderado en diez tramos.</p>"+
      [-1,0,1,2].map(i=>reliability(rows,i)).join(""))}
      ${box("Patrones de error","<p>Las filas indican el pronóstico y las columnas el resultado final. Un exceso positivo indica sobreconfianza en puntos porcentuales.</p>"+
        table(["Pronóstico",...labels,"Exceso"],matrix))}</div>`+
      box("Estabilidad mensual",table(["Mes UTC","Partidos","Acierto","Brier","Var. Brier"],trendRows)+
      "<p>Varianza descriptiva de las pérdidas individuales con al menos dos registros.</p>")+
      box("Error mensual de los totales",`<div class="perf-monthly-filter">
        <label for="perfMonthlyStat">Variable</label>
        <select id="perfMonthlyStat">${Object.entries(stats).map(([key,label])=>
          `<option value="${key}" ${key===monthlyStat?"selected":""}>${esc(label)}</option>`).join("")}</select>
        </div><div id="perfMonthlyErrors" aria-live="polite">${monthlyErrors(byPeriod)}</div>
        <p>Solo cuentan los partidos con un total previsto y observado. Un sesgo positivo indica sobreestimación. La varianza se muestra a partir de dos partidos.</p>`);
  }

  function comparisons(rows,version,hideSimulation=false) {
    const groups=new Map();
    function add(a,b,row,kind) {
      const names=[versionName(a),versionName(b)];
      if(version&&!names.includes(version)) return;
      const key=JSON.stringify([...names,kind]);
      if(!groups.has(key)) groups.set(key,{names,kind,left:[],right:[]});
      const group=groups.get(key);
      group.left.push(evaluate({...row,p:a.p}));
      group.right.push(evaluate({...row,p:b.p}));
    }
    for(const row of rows) {
      const versions=[...(row.versions||[])].sort((a,b)=>versionName(a).localeCompare(versionName(b)));
      for(const [i,v] of versions.entries()) {
        if(v.role==="candidate"&&!hideSimulation) add({role:"base",version:v.base_version,p:v.base},v,row,"Misma simulación");
        for(const other of versions.slice(i+1)) {
          if(v.role===other.role) add(v,other,row,"Mismos partidos");
        }
      }
    }
    if(!groups.size) return "";
    const result=[];
    for(const {names,kind,left,right} of groups.values()) {
      const scores=[metrics(left),metrics(right)];
      result.push([kind,...names,left.length,...scores.map(m=>pct(m.accuracy,1)),...scores.map(m=>fmt(m.brier,4))]);
    }
    return box("Versiones emparejadas",table(["Criterio","A","B","N","Acierto A","Acierto B","Brier A","Brier B"],result)+
      "<p>Cada fila usa únicamente los encuentros comunes. Las comparaciones entre versiones de la misma familia usan su última previa y pueden tener distintas horas de captura. El candidato se compara con la base de su propia simulación.</p>");
  }

  function marketScores(rows) {
    const groups=new Map();
    for(const r of rows) for(const [key,label] of Object.entries(stats)) {
      const total=r.actual[key];
      if(!Number.isFinite(total)) continue;
      for(const [line,prob] of Object.entries(r.markets?.[key]||{})) {
        const p=prob?.over;
        if(!Number.isFinite(p)||p<0||p>1||!Number.isFinite(+line)||total===+line) continue;
        const name=label+" > "+fmt(+line,1);
        if(!groups.has(name)) groups.set(name,[]);
        groups.get(name).push([p,Number(total>+line)]);
      }
    }
    if(!groups.size) return "";
    return box("Rendimiento por línea",table(["Mercado","Partidos","Previsto","Observado","Acierto","Brier"],
      Array.from(groups,([name,values])=>[name,values.length,pct(mean(values.map(x=>x[0])),1),pct(mean(values.map(x=>x[1])),1),
        pct(mean(values.map(([p,y])=>Number((p>=.5)===Boolean(y)))),1),fmt(mean(values.map(([p,y])=>(p-y)**2)),4)]))+
      "<p>Acierto según el lado más probable de la línea. Se excluyen los resultados iguales al umbral.</p>");
  }

  function outcomeBreakdown(group) {
    if (!group.verified || group.outcomes?.length !== 3) return "";
    const labels = ["Local", "Empate", "Visitante"];
    const rows = group.outcomes.flatMap((outcome,i) =>
      ["base","candidate"].map(model => {
        const data = outcome[model];
        return [labels[i], model === "base" ? "Base" : "Candidato",
          `${outcome.observed} de ${group.verified} · ${pct(outcome.observed/group.verified,1)}`,
          pct(data.probability,1), fmt(data.bias*100,2)+" pp",
          data.picks ? `${data.hits} de ${data.picks}` : "Sin elecciones"];
      }));
    return `<details><summary>Desglose 1X2 · Probabilidades y favoritos</summary>
      <p>El sesgo compara la probabilidad media con la frecuencia observada. Un valor positivo indica sobreestimación en estos partidos.</p>
      ${table(["Resultado","Motor","Observado","Prob. media","Sesgo","Aciertos como favorito"],rows)}
      <p>La última columna cuenta aciertos solo cuando el motor dio a ese resultado la probabilidad más alta. En caso de igualdad se sigue el orden 1, X, 2.</p>
    </details>`;
  }

  function prospective(groups) {
    if(!Array.isArray(groups)||!groups.length) return "";
    const number=(v,d=4)=>Number.isFinite(v)?fmt(v,d):"—";
    const percent=v=>Number.isFinite(v)?pct(v,1):"—";
    const points=v=>Number.isFinite(v)?fmt(v*100,2)+" pp":"—";
    return `<section class="perf-prospective"><p class="eyebrow">Seguimiento prospectivo</p>
      <h2>Base y candidato, partido a partido</h2>
      <p>Comparación de simulaciones guardadas antes del inicio en tu historial completo. Cada comparación usa la misma simulación. Los partidos sin marcador verificado quedan pendientes.</p>
      ${groups.map(g=>`<article class="perf-prospective-group"><h3>${esc(g.base_version)} · ${esc(g.version)}</h3>
        <p><strong>${g.verified}</strong> verificados · <strong>${g.pending}</strong> pendientes · ${g.total} en total</p>
        <div class="validation-progress">
          <strong>${g.accuracy_delta_ci95 ? "Intervalo disponible" : "Recopilando evidencia"} · Mínimos para el intervalo del 95 %</strong>
          <label>Partidos verificados · ${g.verified} / 30
            <progress max="30" value="${Math.min(30,g.verified)}"></progress></label>
          <label>Días UTC distintos · ${g.verified_days} / 10
            <progress max="10" value="${Math.min(10,g.verified_days)}"></progress></label>
        </div>
        ${table(["Medida","Base","Candidato","Diferencia"],[
          ["Acierto",percent(g.base?.accuracy),percent(g.candidate?.accuracy),points(g.delta?.accuracy)],
          ["Brier",number(g.base?.brier),number(g.candidate?.brier),number(g.delta?.brier)],
          ["Pérdida logarítmica",number(g.base?.log_loss),number(g.candidate?.log_loss),number(g.delta?.log_loss)],
          ["Sesgo de empates",points(g.base?.draw_bias),points(g.candidate?.draw_bias),points(g.delta?.draw_bias)]])}
        ${outcomeBreakdown(g)}
        <p>${g.accuracy_delta_ci95?`Intervalo del 95 % para la diferencia de acierto de ${points(g.accuracy_delta_ci95[0])} a ${points(g.accuracy_delta_ci95[1])}, con remuestreo por día UTC.`:"Se necesitan ambos mínimos. Alcanzarlos no cambia el motor principal."}</p></article>`).join("")}
      <p>La diferencia se calcula restando la base al candidato. «pp» indica puntos porcentuales. Un Brier y una pérdida menores son mejores. Un sesgo positivo indica que se sobreestiman los empates.</p></section>`;
  }

  function personal() {
    const days=Number($("#perfDays").value), league=$("#perfLeague").value, version=$("#perfVersion").value;
    const items=data.items.filter(r=>(!days||r.kickoff>=Date.now()/1000-days*86400)&&
      (!league||r.league===league)).map(r=>project(r,version)).filter(Boolean);
    const pending=items.filter(r=>!r.score);
    const rows=items.filter(r=>r.score).map(r=>evaluate(r));
    const m=metrics(rows);
    let html=cards([
      ["Previas",items.length,"Última antes del inicio"],
      ["Acierto 1X2",rows.length?pct(m.accuracy,1):"—",m.correct+" de "+rows.length+" evaluados"],
      ["Brier",rows.length?fmt(m.brier,4):"—","Menor es mejor"],
      ["Sin marcador",pending.length,"Pendientes de verificar"]
    ]);
    const showProspective=!days&&!league&&!version&&Array.isArray(data.paired)&&data.paired.length>0;
    if(showProspective) html+=prospective(data.paired);
    if (!rows.length) html+=`<div class="perf-hero"><div><p class="eyebrow">Seguimiento personal</p>
      <h2>${pending.length?"Falta confirmar el marcador":"Sin previas en esta selección"}</h2>
      <p>Tu cuaderno contiene ${data.simulated} partidos simulados en total. Solo evaluamos pronósticos guardados antes del inicio con resultado a los 90 minutos. Actualiza los resultados en el cuaderno.</p>
      <button class="primary-button" data-go="journal">Abrir cuaderno</button> <button class="soft-button" data-go="archive">Explorar 703 partidos</button></div>
      <svg viewBox="0 0 260 170" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="5" width="250" height="160" rx="9"/><path d="M130 5v160M5 40h40v90H5m250 0h-40V40h40"/><circle cx="130" cy="85" r="28"/><path stroke-dasharray="5" d="M35 94L86 44l79 71 65-48"/><g fill="currentColor"><circle cx="35" cy="94" r="6"/><circle cx="86" cy="44" r="6"/><circle cx="165" cy="115" r="6"/><circle cx="230" cy="67" r="6"/></g></svg></div>`;
    if (rows.length) {
      const bins=[0,.4,.5,.6,.7,.8,.9].map((v,i,a)=>rows.filter(r=>r.confidence>=v&&r.confidence<(a[i+1]??1.01))).filter(b=>b.length);
      html+=`<div class="perf-grid">${box("Evolución del acierto",trend(rows))}
        ${box("Calibración del favorito","<p>Acierto observado frente a la confianza media de cada grupo (marca vertical).</p>"+
          bins.map(b=>{const c=mean(b.map(r=>r.confidence));return bar(pct(c,1)+" de confianza · "+b.length+" partidos",metrics(b).accuracy,c)}).join(""))}</div>`;
      html+=box("Acierto por competición",Array.from(new Set(rows.map(r=>r.league))).map(l=>{
        const group=rows.filter(r=>r.league===l);
        return bar(l+" · "+group.length,metrics(group).accuracy);
      }).join(""));
      html+=diagnostic(rows)+comparisons(rows,version,showProspective)+marketScores(rows);
      const paired=rows.filter(r=>r.alt);
      if(paired.length) html+=box("Comparación directa",renderPairedForecasts({base:metrics(paired),preview:metrics(paired.map(r=>evaluate(r,"alt")))}));
      const errors=[];
      for(const [key,label] of Object.entries(stats)) {
        const diffs=rows.filter(r=>Number.isFinite(r.predicted[key])&&Number.isFinite(r.actual[key])).map(r=>r.predicted[key]-r.actual[key]);
        if(!diffs.length) continue;
        const bias=mean(diffs);
        errors.push([label,diffs.length,fmt(mean(diffs.map(Math.abs))),fmt(bias),fmt(mean(diffs.map(x=>(x-bias)**2)))]);
      }
      if(errors.length) html+=box("Error de los totales",table(["Variable","Partidos","Error absoluto medio","Sesgo","Varianza"],errors)+"<p>Un sesgo positivo indica sobreestimación.</p>");
      const misses=rows.filter(r=>!r.hit).reverse().slice(0,10);
      if(misses.length) html+=box("Últimos fallos",table(["Fecha","Partido","Pronóstico","Confianza","Resultado"],misses.map(r=>[date(r),match(r),["Local","Empate","Visitante"][r.pick],pct(r.confidence,1),r.score.join(" – ")])));
    }
    if(pending.length) html+=box("Pendientes de verificación",table(["Fecha","Partido","Liga","Local","Empate","Visitante"],pending.map(r=>[date(r),match(r),r.league,...r.p.map(v=>pct(v,1))])));
    return html;
  }

  function draw() {
    $("#performanceBody").innerHTML=historical?retrospective():personal();
    const selector=$("#perfMonthlyStat");
    if(selector) selector.onchange=()=>{
      monthlyStat=selector.value;
      $("#perfMonthlyErrors").innerHTML=monthlyErrors(monthGroups);
    };
  }

  async function load(useArchive=historical) {
    historical=useArchive;
    const id=++request;
    $("#perfFilters").hidden=historical;
    $("#archive").setAttribute("aria-pressed",historical);
    $("#personal").setAttribute("aria-pressed",!historical);
    $("#performanceBody").textContent="Cargando…";
    try {
      const result=await api(historical?"/routes.json":"/api/performance");
      if(id!==request) return;
      if(historical) archive=result;
      else {
        data=result;
        for(const [selector,key] of [["#perfLeague","league"],["#perfVersion","version"]]) {
          const el=$(selector), old=el.value;
          const values=Array.from(new Set(data.items.flatMap(r=>key==="league"?[r.league]:
            ["Base · "+r.version,...(r.versions||[]).map(versionName)]))).sort();
          el.replaceChildren(new Option(key==="league"?"Todas":"Última base",""),...values.map(v=>new Option(v,v)));
          if(values.includes(old)) el.value=old;
        }
      }
      draw();
    } catch(e) {
      if(id===request) $("#performanceBody").textContent="No se pudo cargar el rendimiento. "+e.message;
    }
  }
  return {load,draw};
})();

function loadPerformance(){return performancePanel.load();}
function bindPerformance() {
  $("#openPerformance").onclick=()=>setView("performance");
  $("#perfReload").onclick=loadPerformance;
  $("#personal").onclick=()=>performancePanel.load(false);
  $("#archive").onclick=()=>performancePanel.load(true);
  $("#perfFilters").onchange=()=>performancePanel.draw();
  $("#performanceBody").onclick=e=>{
    if(e.target.dataset.go==="archive") performancePanel.load(true);
    if(e.target.dataset.go==="journal") setView("journal");
  };
  const compact=on=>{
    document.body.classList.toggle("compact-list",on);
    $("#density").setAttribute("aria-pressed",on);
  };
  try {compact(localStorage.getItem("compactList")==="1");} catch {}
  $("#density").onclick=()=>{
    const on=!document.body.classList.contains("compact-list");
    compact(on);
    try {localStorage.setItem("compactList",on?"1":"0");} catch {}
  };
}
