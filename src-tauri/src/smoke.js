window.addEventListener("DOMContentLoaded", async () => {
  try {
    const health = await (await fetch("/api/health")).json();
    if (health.model === "none" || !health.model || health.version !== "2.1.0") throw Error();
    for (let i = 0; i < 150; i++) {
      if (document.querySelector("#brandVersion")?.textContent === "v2.1.0") {
        const history = await (await fetch("/api/predictions")).json();
        if (!Array.isArray(history.predictions) || history.predictions.length !== 0) throw Error();
        document.title = "SOFA_OK";
        return;
      }
      await new Promise(resolve => setTimeout(resolve, 100));
    }
  } catch {}
  document.title = "SOFA_ERROR";
}, {once:true});
