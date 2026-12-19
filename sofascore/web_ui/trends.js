const trendExplorer = {
  kind: "team", name: "", metric: "goals", names: null, points: null, error: "", request: 0,
};

function renderTrendExplorer() {
  const state = trendExplorer;
  const metrics = {
    goals: state.kind === "team" ? "Goles a favor" : "Goles totales",
    ...(state.kind === "team" ? { goals_against: "Goles en contra" } : {}),
    cards: "Tarjetas", fouls: "Faltas", shots: "Remates", corners: "Córners",
  };
  const options = (values, active) => Object.entries(values).map(([value, label]) =>
    `<option value="${value}"${value === active ? " selected" : ""}>${label}</option>`).join("");
  const points = state.points || [];
  const measured = points.filter((point) => Number.isFinite(point[state.metric]));
  const average = measured.reduce((sum, point) => sum + point[state.metric], 0) / measured.length;
  const maximum = Math.max(1, ...measured.map((point) => point[state.metric]));
  const formatter = new Intl.NumberFormat("es", { maximumFractionDigits: 2 });
  return `<section class="trend-explorer" aria-label="Series históricas locales">
    <h3>Series históricas locales</h3>
    <form data-trend-search>
      <label>Grupo<select name="kind">${options({ team: "Equipo", league: "Competición", referee: "Árbitro" }, state.kind)}</select></label>
      <label>Nombre<input required maxlength="160" name="name" list="trend-names" value="${esc(state.name)}" autocomplete="off"></label>
      <datalist id="trend-names">${(state.names || []).map((name) => `<option value="${esc(name)}"></option>`).join("")}</datalist>
      <label>Métrica<select name="metric">${options(metrics, state.metric)}</select></label>
      <button type="submit">Consultar</button>
    </form>
    <p class="trend-feedback" role="status">${esc(state.error || (
      state.points === null ? "Consulta hasta 60 partidos finalizados del historial local." :
      !points.length ? "No hay partidos finalizados para ese nombre en el historial local." :
      !measured.length ? "No hay observaciones de esta métrica para los partidos encontrados." :
      `Promedio ${formatter.format(average)} · ${measured.length} de ${points.length} partidos con datos`
    ))}</p>
    ${points.length ? `<div class="trend-table"><table>
      <thead><tr><th scope="col">Fecha</th><th scope="col">Encuentro</th><th scope="col">Marcador</th>
      <th scope="col">${metrics[state.metric]}</th></tr></thead>
      <tbody>${points.map((point) => {
        const value = point[state.metric];
        const available = Number.isFinite(value);
        return `<tr><td>${esc(point.day || "—")}</td><td>${esc(point.home)} · ${esc(point.away)}</td>
          <td>${esc(point.score)}</td><td class="trend-value">${available
            ? `<meter aria-label="${metrics[state.metric]}" min="0" max="${maximum}" value="${value}"></meter> ${formatter.format(value)}`
            : "—"}</td></tr>`;
      }).join("")}</tbody>
    </table></div>` : ""}
  </section>`;
}

function refreshTrendExplorer() {
  const panel = document.querySelector(".trend-explorer");
  if (panel) panel.outerHTML = renderTrendExplorer();
}

async function loadTrendExplorer(kind, name = "") {
  if (!name) {
    try {
      const response = await api(`/api/trends?${new URLSearchParams({ kind })}`);
      if (kind !== trendExplorer.kind) return;
      trendExplorer.names = response.names;
      const names = document.querySelector("#trend-names");
      if (names) names.innerHTML = response.names.map((value) =>
        `<option value="${esc(value)}"></option>`).join("");
    } catch {
      // The name field also accepts input without suggestions.
    }
    return;
  }
  const request = ++trendExplorer.request;
  try {
    const query = new URLSearchParams({ kind, name });
    const response = await api(`/api/trends?${query}`);
    if (request !== trendExplorer.request || kind !== trendExplorer.kind) return;
    trendExplorer.points = response.points;
    trendExplorer.error = "";
  } catch (error) {
    if (request !== trendExplorer.request || kind !== trendExplorer.kind) return;
    trendExplorer.error = error.message;
  }
  refreshTrendExplorer();
}

document.addEventListener("focusin", (event) => {
  if (event.target.matches("[data-trend-search] [name=name]") && trendExplorer.names === null) {
    loadTrendExplorer(trendExplorer.kind);
  }
});

document.addEventListener("change", (event) => {
  if (!event.target.closest("[data-trend-search]")) return;
  if (event.target.name === "kind") {
    trendExplorer.request++;
    Object.assign(trendExplorer, { kind: event.target.value, name: "", metric: "goals", names: null, points: null, error: "" });
    refreshTrendExplorer();
    loadTrendExplorer(trendExplorer.kind);
  }
  if (event.target.name === "metric") {
    trendExplorer.name = event.target.form.elements.name.value;
    trendExplorer.metric = event.target.value;
    refreshTrendExplorer();
  }
});

document.addEventListener("submit", (event) => {
  if (!event.target.matches("[data-trend-search]")) return;
  event.preventDefault();
  const name = event.target.elements.name.value.trim();
  if (!name) return;
  Object.assign(trendExplorer, { name, points: null, error: "Consultando historial…" });
  refreshTrendExplorer();
  loadTrendExplorer(trendExplorer.kind, name);
});
