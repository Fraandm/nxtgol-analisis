"use strict";

const radarPanel = (() => {
  const outcomes = ["home", "draw", "away"];
  const labels = ["Local", "Empate", "Visitante"];
  const signals = [
    { id: "solid", title: "Pronóstico sólido", rule: "Favorito con al menos 60 % y 20 puntos de ventaja, con confianza y calidad de datos de al menos 70 %." },
    { id: "uncertain", title: "Pronóstico abierto", rule: "El favorito tiene menos de 45 % o aventaja a la segunda opción por un máximo de 10 puntos." },
    { id: "disagreement", title: "Discrepancia", rule: "Los modelos del conjunto difieren en el favorito, o el conjunto y la previa principal favorecen resultados distintos." },
    { id: "away", title: "Favorito visitante", rule: "La victoria visitante es la opción más probable y alcanza al menos 45 %." },
    { id: "upset", title: "Posible sorpresa visitante", rule: "La victoria visitante tiene al menos 30 % de probabilidad y queda por debajo del favorito por un máximo de 15 puntos." },
    { id: "goals", title: "Previsión alta de goles", rule: "La probabilidad de al menos 3 goles alcanza el 60 %. Si falta ese cálculo, la señal se basa en una media prevista de al menos 3 goles." },
    { id: "quality-high", title: "Calidad alta", rule: "La calidad de datos registrada alcanza al menos el 85 %." },
    { id: "quality", title: "Calidad baja", rule: "La calidad de datos registrada es inferior al 60 %." },
    { id: "change", title: "Cambio de previa", rule: "Alguna opción 1X2 varió al menos 5 puntos porcentuales frente a la previa anterior disponible." },
  ];

  const byId = new Map(signals.map(signal => [signal.id, signal]));
  const formatMargin = value => `${fmt(value * 100, 1)} pp`;
  const formatDelta = value => `${value > 0 ? "+" : ""}${formatMargin(value)}`;
  const valid = value => Number.isFinite(value) && value >= 0 && value <= 1;
  const readWinner = winner => {
    const values = outcomes.map(key => winner?.[key]);
    return values.every(valid) ? values : null;
  };
  const ranking = values => values.map((value, index) => ({ value, index })).sort((a, b) => b.value - a.value);
  const competition = match => match.tournament?.name || "Sin competición";
  const matchTitle = match => `${teamName(match.home_team)} – ${teamName(match.away_team)}`;

  let root, filter = "", league = "", query = "", upcomingOnly = true;

  function entry(match) {
    const card = desk.card(match);
    const values = readWinner(card.winner);
    const previous = readWinner(card.previous?.winner);
    const candidate = readWinner(card.candidate);
    const goals = card.totals?.goals;
    const tags = new Map();
    const confirmed = Number.isFinite(card.models) && card.models > 1 && Number.isFinite(card.agreement);
    const split = confirmed && card.agreement < card.models;
    let deltas, biggest;

    if (values) {
      const [first, second] = ranking(values);
      const margin = first.value - second.value;
      if (first.value >= .60 && margin >= .20 - 1e-9 && valid(card.confidence) && card.confidence >= .70 && valid(card.quality) && card.quality >= .70) {
        tags.set("solid", `${labels[first.index]} ${pct(first.value, 1)}, con ${formatMargin(margin)} de ventaja.`);
      }
      if (first.value < .45 || margin <= .10 + 1e-9) {
        tags.set("uncertain", `${labels[first.index]} ${pct(first.value, 1)}. Distancia a la segunda opción de ${formatMargin(margin)}.`);
      }
      if (first.index === 2 && first.value >= .45 && margin > 0) tags.set("away", `Victoria visitante al ${pct(first.value, 1)}.`);
      const awayGap = first.value - values[2];
      if (values[2] >= .30 && awayGap > 0 && awayGap <= .15 + 1e-9) {
        tags.set("upset", `Victoria visitante al ${pct(values[2], 1)}, a ${formatMargin(awayGap)} del favorito.`);
      }
      if (candidate) {
        const [leader, runnerUp] = ranking(candidate);
        if (margin > 0 && leader.value > runnerUp.value && first.index !== leader.index) {
          tags.set("disagreement", `Previa principal: ${labels[first.index]}. Conjunto: ${labels[leader.index]}.`);
        }
      }
      if (previous) {
        deltas = values.map((value, index) => value - previous[index]);
        biggest = deltas.reduce((best, value, index) => Math.abs(value) > Math.abs(deltas[best]) ? index : best, 0);
        if (Math.abs(deltas[biggest]) >= .05 - 1e-9) {
          tags.set("change", `${labels[biggest]} pasó de ${pct(previous[biggest], 1)} a ${pct(values[biggest], 1)} (${formatDelta(deltas[biggest])}).`);
        }
      }
    }

    if (split) {
      const agreement = `${card.agreement} de ${card.models} modelos coinciden en el favorito del conjunto.`;
      tags.set("disagreement", [tags.get("disagreement"), agreement].filter(Boolean).join(" "));
    }
    if (valid(card.over25)) {
      if (card.over25 >= .60) tags.set("goals", `${pct(card.over25, 1)} de probabilidad de al menos 3 goles.`);
    } else if (Number.isFinite(goals) && goals >= 3) {
      tags.set("goals", `${fmt(goals, 2)} goles estimados de media.`);
    }
    if (valid(card.quality) && card.quality >= .85) tags.set("quality-high", `Calidad de datos del ${pct(card.quality, 1)}.`);
    if (valid(card.quality) && card.quality < .60) tags.set("quality", `Calidad de datos del ${pct(card.quality, 1)}.`);
    return { match, card, values, goals, tags, deltas, biggest };
  }

  function renderEntry({ match, card, values, goals, tags, deltas, biggest }) {
    const metric = (label, value) => `<div><dt>${label}</dt><dd>${value}</dd></div>`;
    return `<article class="radar-match">
      <header>
        <p>${esc(competition(match))} · ${esc(formatDateTime(match.start_timestamp))}</p>
        <h3><button type="button" data-radar-match="${Number(match.id)}">${esc(matchTitle(match))}</button></h3>
      </header>
      ${values ? `<dl class="radar-probs">${values.map((value, index) => `<div>
        <dt>${labels[index]}</dt><dd>${pct(value, 1)}</dd>
        <meter min="0" max="1" value="${value}" aria-hidden="true"></meter>
      </div>`).join("")}</dl>` : '<p class="radar-muted">Sin probabilidades 1X2 disponibles</p>'}
      <dl class="radar-metrics">
        ${metric("Confianza", pct(card.confidence, 1))}
        ${metric("Calidad de datos", pct(card.quality, 1))}
        ${metric("Media de goles", fmt(goals, 2))}
        ${valid(card.over25) ? metric("Más de 2,5 goles", pct(card.over25, 1)) : ""}
      </dl>
      ${tags.size ? `<ul class="radar-signals">${signals.filter(({ id }) => tags.has(id)).map(({ id, title }) =>
        `<li data-kind="${id}"><strong>${title}</strong><span>${esc(tags.get(id))}</span></li>`).join("")}</ul>` : ""}
      ${deltas && !tags.has("change") ? `<p class="radar-muted">Mayor variación frente a la previa anterior: ${labels[biggest]} ${formatDelta(deltas[biggest])}.</p>` : ""}
    </article>`;
  }

  function draw() {
    const target = document.querySelector("#radarContent");
    if (!target) return;
    if (root !== target) bind(target);

    const matches = upcomingOnly ? state.matches.filter(match => match.status_type === "notstarted") : state.matches;
    const entries = matches.map(entry);
    const allLeagues = Array.from(new Set(matches.map(competition))).sort((a, b) => a.localeCompare(b, "es"));
    if (!allLeagues.includes(league)) league = "";
    const select = root.querySelector("[data-radar-league]");
    const options = '<option value="">Todas las competiciones</option>' +
      allLeagues.map(name => `<option value="${esc(name)}">${esc(name)}</option>`).join("");
    if (select.dataset.options !== options) {
      select.innerHTML = options;
      select.dataset.options = options;
      select.value = league;
    }

    const search = normalizeText(query);
    const words = search.split(" ");
    const base = entries.filter(({ match }) => {
      if (league && competition(match) !== league) return false;
      if (!search) return true;
      const text = normalizeText(`${matchTitle(match)} ${competition(match)}`);
      return words.every(word => text.includes(word));
    });
    const counts = new Map(signals.map(({ id }) => [id, base.filter(item => item.tags.has(id)).length]));
    for (const option of root.querySelector("[data-radar-signal]").options) {
      option.textContent = option.value ? `${byId.get(option.value).title} (${counts.get(option.value)})` : "Todas las señales";
    }
    const covered = entries.filter(item => item.values).length;
    for (const button of root.querySelectorAll("[data-signal-shortcut]")) {
      const key=button.dataset.signalShortcut;
      button.setAttribute("aria-pressed",String(filter===key));
      button.querySelector("strong").textContent=counts.get(key);
    }
    const shown = base.filter(item => !filter || item.tags.has(filter));
    root.querySelector(".radar-coverage").textContent = `${covered} de ${entries.length} partidos con previa 1X2`;
    root.querySelector(".radar-status").textContent =
      `${shown.length} de ${entries.length} partidos visibles`;
    root.querySelector("[data-radar-reset]").hidden = !(search || league || filter);
    root.querySelector("[data-radar-clear]").hidden = !query;
    root.querySelector(".radar-results").innerHTML = shown.map(renderEntry).join("") ||
      `<p class="radar-empty">${matches.length ? "No hay partidos que coincidan con estos filtros." :
        upcomingOnly && state.matches.length ? "No hay partidos pendientes de empezar en esta jornada." :
          "No hay partidos disponibles en esta jornada."}</p>`;
    root.querySelector(".radar-no-previews").hidden = covered > 0 || matches.length === 0;
  }

  function bind(target) {
    root = target;
    root.innerHTML = `
      <div class="radar-intro">
        <div><h2>Radar NxtGol</h2><p>Señales de las previas guardadas en Mi jornada.</p></div>
        <div class="radar-intro-actions">
          <p class="radar-coverage"></p>
          <button type="button" class="primary-button" data-radar-desk>Analizar jornada</button>
        </div>
      </div>
      <div class="radar-shortcuts">${[["solid","Sólidos"],["uncertain","Abiertos"],["upset","Sorpresa visitante"],["disagreement","Discrepancias"],["goals","Muchos goles"]].map(([key,label])=>`<button type="button" data-signal-shortcut="${key}" data-kind="${key}"><strong>0</strong>${label}</button>`).join("")}</div>
      <label class="radar-upcoming"><input type="checkbox" data-radar-upcoming> Solo partidos sin iniciar</label>
      <div class="radar-filters">
        <div class="radar-query-field"><label for="radarQuery">Buscar partido</label><div class="radar-search"><input id="radarQuery" type="search" data-radar-query placeholder="Equipo o competición"><button type="button" data-radar-clear aria-label="Limpiar búsqueda">Limpiar</button></div></div>
        <label>Competición<select data-radar-league></select></label>
        <label>Señal<select data-radar-signal><option value="">Todas las señales</option>
          ${signals.map(({ id, title }) => `<option value="${id}">${title}</option>`).join("")}
        </select></label>
      </div>
      <details class="radar-guide"><summary>Cómo se calculan las señales</summary>
        <dl>${signals.map(({ title, rule }) => `<div><dt>${title}</dt><dd>${rule}</dd></div>`).join("")}</dl>
        <p>Si faltan los datos de una señal, se omite. «pp» indica puntos porcentuales.</p>
      </details>
      <div class="radar-summary"><p class="radar-status" role="status"></p>
        <button type="button" data-radar-reset hidden>Quitar filtros</button></div>
      <p class="radar-no-previews radar-muted" hidden>Usa «Analizar jornada» para abrir Mi jornada, donde puedes generar las previas.</p>
      <div class="radar-results"></div>`;

    root.querySelector("[data-radar-query]").value = query;
    root.querySelector("[data-radar-signal]").value = filter;
    root.querySelector("[data-radar-upcoming]").checked = upcomingOnly;
    root.addEventListener("input", ({ target: input }) => {
      if (!input.matches("[data-radar-query]")) return;
      query = input.value;
      draw();
    });
    root.addEventListener("change", ({ target: select }) => {
      if (select.matches("[data-radar-league]")) league = select.value;
      else if (select.matches("[data-radar-signal]")) filter = select.value;
      else if (select.matches("[data-radar-upcoming]")) upcomingOnly = select.checked;
      else return;
      draw();
    });
    root.addEventListener("click", ({ target: clicked }) => {
      const reset = clicked.closest("[data-radar-reset]");
      if (reset || clicked.closest("[data-radar-clear]")) {
        if (reset) {
          league = filter = "";
          root.querySelector("[data-radar-league]").value = "";
          root.querySelector("[data-radar-signal]").value = "";
        }
        query = "";
        const input = root.querySelector("[data-radar-query]");
        input.value = "";
        draw();
        input.focus();
        return;
      }
      const shortcut=clicked.closest("[data-signal-shortcut]");
      if(shortcut){
        filter=filter===shortcut.dataset.signalShortcut?"":shortcut.dataset.signalShortcut;
        root.querySelector("[data-radar-signal]").value=filter;
        draw();
        return;
      }
      if (clicked.closest("[data-radar-desk]")) {
        setView("desk");
        document.querySelector("#deskBatch")?.focus();
        return;
      }
      const button = clicked.closest("[data-radar-match]");
      if (!button) return;
      setView("matches");
      selectMatch(Number(button.dataset.radarMatch));
    });
  }

  function load() {
    draw();
  }

  return { load, draw };
})();
