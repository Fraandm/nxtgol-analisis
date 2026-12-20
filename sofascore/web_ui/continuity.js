"use strict";
const continuity = (() => {
  let enabled = false, timer = null, restoring = false;
  const mainWindow = () => !window.opener && !new URLSearchParams(location.search).has("panel");
  const snapshot = () => ({view:state.activeView, day:state.date, match:state.selectedId ?? null});
  function changed() {
    if (!enabled || restoring || !mainWindow()) return;
    clearTimeout(timer);
    timer = setTimeout(() => { fetch("/api/session", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(snapshot())}).catch(()=>{}); },350);
  }
  async function bind() {
    if (enabled || !mainWindow()) return;
    enabled = true;
    let saved;
    try { const response = await fetch("/api/session"); if (!response.ok) return; saved = await response.json(); } catch (_) { return; }
    if (!saved || !saved.view || !saved.day) return;
    const current = snapshot();
    if (saved.view === current.view && saved.day === current.day && (saved.match ?? null) === current.match) return;
    const banner=document.createElement("section"); banner.setAttribute("role","region"); banner.setAttribute("aria-label","Recuperar sesión");
    banner.style.cssText="margin:12px;padding:14px;border:1px solid var(--border);border-radius:12px;background:var(--surface-solid)";
    const text=document.createElement("p"); text.textContent=`Hay una sesión anterior del ${saved.day}. Puedes recuperar la vista y el partido guardados.`;
    const restore=document.createElement("button"); restore.type="button"; restore.className="primary-button"; restore.textContent="Recuperar sesión";
    const dismiss=document.createElement("button"); dismiss.type="button"; dismiss.className="soft-button"; dismiss.textContent="Ahora no"; dismiss.style.marginLeft="8px";
    banner.append(text,restore,dismiss); (document.querySelector("main") || document.body).prepend(banner);
    dismiss.addEventListener("click",()=>{banner.remove(); changed();});
    restore.addEventListener("click",async()=>{
      restore.disabled=true; restoring=true;
      try {
        if (saved.day !== state.date) { state.date=saved.day; updateDayCaption(); await loadDay(); }
        const nav=Array.from(document.querySelectorAll(".nav-item")).find(x=>x.dataset.view===saved.view);
        if (nav) setView(saved.view);
        if (saved.match != null) { const match=state.matchesById.get(Number(saved.match)); if (match) selectMatchObject(match,{autoAnalyze:false}); }
        banner.remove();
      } catch (_) { text.textContent="No se pudo recuperar la sesión. Puedes intentarlo de nuevo."; restore.disabled=false; }
      finally { restoring=false; changed(); }
    });
  }
  return {bind,changed};
})();
