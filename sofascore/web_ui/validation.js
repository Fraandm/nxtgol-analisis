"use strict";
const validationPanel = (() => {
  let data = null, error = null;
  const esc = value => String(value ?? "—").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const count = value => Number.isFinite(value) ? value : "—";
  const date = value => Number.isFinite(value) ? new Date(value * 1000).toLocaleString("es-ES", {timeZone:"UTC", dateStyle:"medium", timeStyle:"short"}) + " UTC" : "Sin información";
  const progress = (label, value, goal, note) => `<article class="validation-card"><span>${label}</span><strong>${count(value)} <small>/ ${goal}</small></strong><progress max="${goal}" value="${Number.isFinite(value) ? Math.max(0, Math.min(value, goal)) : 0}"></progress><p>${note}</p></article>`;
  const section = (title, body) => `<section class="validation-section"><h3>${title}</h3>${body}</section>`;
  const rows = entries => `<dl class="validation-rows">${entries.map(([k,v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`;
  function draw() {
    const root = document.getElementById("validationContent");
    if (!root) return;
    if (error || !data || !data.available) { root.innerHTML = `<div class="validation-empty"><h2>Validación independiente</h2><p>${error ? "No se pudieron cargar los datos de validación." : data ? "Los datos de validación todavía no están disponibles." : "Cargando datos de validación…"}</p></div>`; return; }
    const d = data, context = d.context || {}, states = {ready:"Preparada",running:"En ejecución",disabled:"Desactivada",unknown:"Desconocido",error:"Error"};
    const ctx = (label, x) => [label, x ? `Guardados: ${count(x.saved)} · Errores: ${count(x.errors)} · Confirmados: ${count(x.confirmed)}` : "Sin información"];
    root.innerHTML = `<div class="validation-view"><header class="validation-header"><div><span class="validation-eyebrow">MOTOR EXPERIMENTAL</span><h2>Validación independiente</h2><p>Solo cuentan los pares con resultado verificado. Las métricas de acierto se mantienen ocultas durante la evaluación.</p></div><span class="validation-badge">${d.closed === true ? "Cerrada" : d.closed === false ? "En curso" : "Estado desconocido"}</span></header>
      <div class="validation-cards">${progress("Pares verificados",d.paired,500,"Mínimo de 500 partidos")}${progress("Días UTC",d.days,10,"Objetivo: 10 días")}${progress("Competiciones",d.leagues,2,"Objetivo: 2 competiciones")}</div>
      <div class="validation-grid">${section("Cobertura de la muestra",rows([["Registrados",count(d.registered)],["Elegibles",count(d.eligible)],["Previsiones 2.1.2",count(d.baseline)],["Previsiones experimentales",count(d.candidate)],["Días registrados",count(d.registered_days)],["Competiciones registradas",count(d.registered_leagues)]]))}
      ${section("Estado del registro",rows([["Huella del modelo",d.integrity === true ? "Correcta" : d.integrity === false ? "Requiere revisión" : "Sin información"],["Última captura",date(d.last_capture)],["Candidato",d.version || "Sin información"]]))}
      ${section("Contexto de captura",rows([ctx("Inicial",context.initial),ctx("Tardío",context.late)]))}
      ${section("Exclusiones",d.exclusions && Object.keys(d.exclusions).length ? rows(Object.entries(d.exclusions).map(([k,v])=>[({cancelled:"Cancelados",rescheduled:"Reprogramados",postponed:"Aplazados"})[k]||k,v])) : '<p>Sin exclusiones registradas.</p>')}
      ${section("Próximos partidos · UTC",Array.isArray(d.upcoming) && d.upcoming.length ? rows(d.upcoming.map(x=>[x.day,`${count(x.count)} partidos`])) : '<p>No hay próximas capturas disponibles.</p>')}
      ${section("Agenda incompleta",Array.isArray(d.incomplete_schedule_days) && d.incomplete_schedule_days.length ? `<p>${d.incomplete_schedule_days.map(esc).join(", ")}</p>` : '<p>No hay días incompletos registrados.</p>')}
      ${section("Tareas",Array.isArray(d.tasks) && d.tasks.length ? rows(d.tasks.map(x=>[x.name,`${states[x.state] || "Desconocido"} · Próxima: ${date(x.next)}`])) : '<p>Sin información de tareas.</p>')}</div></div>`;
  }
  async function load() { error = null; try { const response = await fetch("/api/validation"); if (!response.ok) throw new Error("HTTP " + response.status); data = await response.json(); } catch (e) { error = e; data = null; } draw(); }
  return {load, draw};
})();
