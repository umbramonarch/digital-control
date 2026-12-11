import { closeActiveStreams, fetchJson, runJob } from "/api.js?v=2";
import { renderPlot, restyleAllPlots } from "/plot.js?v=2";
import { renderMath } from "/math.js?v=2";

const THEMES = ["datasheet", "instrument", "workflow"];
let _deck = null;
let _activeSlideId = null;
let _activeTheme = "datasheet";
let _slidePhase = "Idle";
let _mountToken = 0;

async function boot() {
  _deck = await fetchJson("/api/deck");
  const urlTheme = new URLSearchParams(window.location.search).get("theme");
  const savedTheme = localStorage.getItem("deck_theme");
  const initialTheme = THEMES.includes(urlTheme)
    ? urlTheme
    : (THEMES.includes(savedTheme) ? savedTheme : _deck.theme);
  await setTheme(initialTheme, false);

  renderNav();
  const initialSlide = new URLSearchParams(window.location.search).get("slide") || _deck.slides[0].id;
  await openSlide(initialSlide);

  window.addEventListener("keydown", (ev) => {
    if (ev.target && ["INPUT", "SELECT", "TEXTAREA"].includes(ev.target.tagName)) return;
    if (ev.key === "t" || ev.key === "T") {
      const next = THEMES[(THEMES.indexOf(_activeTheme) + 1) % THEMES.length];
      setTheme(next, true);
    } else if (ev.key === "ArrowRight") {
      stepSlide(1);
    } else if (ev.key === "ArrowLeft") {
      stepSlide(-1);
    }
  });
}

async function setTheme(themeId, restylePlots = true) {
  if (!THEMES.includes(themeId)) return;
  _activeTheme = themeId;
  localStorage.setItem("deck_theme", themeId);
  document.documentElement.dataset.theme = themeId;
  const link = document.getElementById("theme-css");
  link.href = `/theme/${themeId}/layout.css?v=2`;
  const mod = await import(`/theme/${themeId}/layout.js?v=2`);
  mod.activate(document.getElementById("app-shell"));
  const sel = document.getElementById("theme-select");
  if (sel) sel.value = themeId;
  if (restylePlots) {
    requestAnimationFrame(() => restyleAllPlots());
  }
}

function renderNav() {
  const nav = document.getElementById("slot-nav");
  nav.innerHTML = _deck.slides.map((s) => `
    <button type="button" class="nav-btn" data-slide="${s.id}">${escapeHtml(s.title)}</button>
  `).join("");
  for (const btn of nav.querySelectorAll(".nav-btn")) {
    btn.addEventListener("click", () => openSlide(btn.dataset.slide));
  }
}

function renderHeader(slide) {
  const header = document.getElementById("slot-header");
  const options = THEMES.map((t) => `<option value="${t}" ${t === _activeTheme ? "selected" : ""}>${t}</option>`).join("");
  header.innerHTML = `
    <div class="header-left">
      <div class="header-eyebrow">${escapeHtml(_deck.title)} // ${escapeHtml(slide.feature)}</div>
      <h1 class="header-title">${escapeHtml(slide.title)}</h1>
    </div>
    <div class="header-right">
      <span class="tag mono" id="slide-phase">${_slidePhase}</span>
      <label class="muted mono" for="theme-select">Theme (T):</label>
      <select id="theme-select" class="theme-select">${options}</select>
    </div>
  `;
  header.querySelector("#theme-select").addEventListener("change", (ev) => {
    setTheme(ev.target.value, true);
  });
}

function stepSlide(delta) {
  const idx = _deck.slides.findIndex((s) => s.id === _activeSlideId);
  if (idx < 0) return;
  const nxt = (_deck.slides.length + idx + delta) % _deck.slides.length;
  openSlide(_deck.slides[nxt].id);
}

async function openSlide(slideId) {
  closeActiveStreams();
  _mountToken += 1;
  const token = _mountToken;
  const isActive = () => token === _mountToken;

  const slide = _deck.slides.find((s) => s.id === slideId) || _deck.slides[0];
  _activeSlideId = slide.id;
  _setPhase("Requesting");

  for (const btn of document.querySelectorAll("#slot-nav .nav-btn")) {
    btn.classList.toggle("active", btn.dataset.slide === slide.id);
  }

  renderHeader(slide);

  const slots = {
    controls: document.getElementById("slot-controls"),
    kpis: document.getElementById("slot-kpis"),
    primary: document.getElementById("slot-primary"),
    secondary: document.getElementById("slot-secondary"),
    status: document.getElementById("slot-status"),
  };
  slots.controls.innerHTML = "";
  slots.kpis.innerHTML = "";
  slots.primary.innerHTML = "";
  slots.secondary.innerHTML = "";

  const prevCss = document.querySelector("link[data-feature-css]");
  if (prevCss) prevCss.remove();
  const featCss = document.createElement("link");
  featCss.rel = "stylesheet";
  featCss.dataset.featureCss = slide.feature;
  featCss.href = `/features/${slide.feature}/view.css?v=2`;
  document.head.appendChild(featCss);

  try {
    _setPhase("Rendering");
    const viewMod = await import(`/features/${slide.feature}/view.js?v=2`);
    if (!isActive()) return;
    await viewMod.mount({
      slide,
      slots,
      isActive,
      api: { fetchJson, runJob, renderPlot, renderMath },
      debounce,
      setStatus: (msg, level = "ok") => {
        if (!isActive()) return;
        if (level === "busy") _setPhase("Requesting");
        else if (level === "ok") _setPhase("Shown");
        else if (level === "error") _setPhase("Error");
        slots.status.dataset.level = level;
        slots.status.innerHTML = `<span>${escapeHtml(msg)}</span><span class="mono">${escapeHtml(slide.id)} [${_activeTheme}]</span>`;
      },
    });
    if (isActive() && _slidePhase === "Rendering") _setPhase("Shown");
  } catch (err) {
    if (!isActive()) return;
    _setPhase("Error");
    slots.primary.innerHTML = `<div class="panel"><div class="panel-head"><h3>${escapeHtml(slide.title)}</h3><span class="tag">${escapeHtml(slide.feature)}</span></div><p class="muted">Feature module unavailable: ${escapeHtml(err.message)}</p></div>`;
    slots.status.dataset.level = "error";
    slots.status.textContent = err.message;
  }
}

function _setPhase(phase) {
  _slidePhase = phase;
  const badge = document.getElementById("slide-phase");
  if (badge) badge.textContent = phase;
}

function debounce(fn, delayMs) {
  let timer = null;
  return (...args) => {
    _setPhase("Stale");
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delayMs);
  };
}

function escapeHtml(txt) {
  return String(txt).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

boot();
