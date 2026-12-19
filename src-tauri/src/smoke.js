window.addEventListener("DOMContentLoaded", async () => {
  try {
    const health = await (await fetch("/api/health")).json();
    if (health.model === "none" || !health.model || !health.version) throw Error();
    for (let i = 0; i < 150; i++) {
      if (document.querySelector("#brandVersion")?.textContent === "v"+health.version) {
        const history = await (await fetch("/api/predictions")).json();
        if (!Array.isArray(history.predictions) || history.predictions.length !== 0) throw Error();
        if (!document.querySelector("#view-desk") || typeof desk === "undefined" ||
            typeof renderTrendExplorer !== "function" || typeof renderScenarioLab !== "function" ||
            !document.querySelector(".live-focus")) throw Error();
        for (const path of ["/api/layout","/api/performance","/routes.json"]) {
          const r = await fetch(path);
          if (!r.ok || !(await r.json())) throw Error(path);
        }
        const pane = window.open("/?panel=performance", "_blank");
        if (!pane) throw Error("panel");
        for (let n=0;n<100;n++) {
          if (pane.document.querySelector("#view-performance.is-active .perf-kpis")) {
            pane.close();
            document.title = "SOFA_OK";
            return;
          }
          await new Promise(resolve=>setTimeout(resolve,100));
        }
        throw Error("panel sin contenido");
      }
      await new Promise(resolve => setTimeout(resolve, 100));
    }
  } catch {}
  document.title = "SOFA_ERROR";
}, {once:true});
