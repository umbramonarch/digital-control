export function renderMath(el, latex) {
  if (!el) return;
  if (window.katex) {
    window.katex.render(String(latex || ""), el, {
      throwOnError: false,
      displayMode: true,
    });
  } else {
    el.textContent = String(latex || "");
  }
}
