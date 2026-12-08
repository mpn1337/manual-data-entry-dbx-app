(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-imp],[data-imp-tab]");
    if (!t) return;
    const dlg = $("#import-dialog");
    if (t.dataset.imp === "open") {
      dlg.setAttribute("closedby", "any");
      dlg.showModal();
    } else if (t.dataset.imp === "close") {
      dlg.close();
    } else if (t.dataset.impTab) {
      $$("[data-imp-tab]", dlg).forEach((b) => b.setAttribute("aria-selected", String(b === t)));
      $$("[data-imp-panel]", dlg).forEach((p) => (p.hidden = p.dataset.impPanel !== t.dataset.impTab));
    }
  });

  document.addEventListener("change", (e) => {
    if (e.target.closest("#imp-errors")) $("#import-dialog").classList.toggle("has-errors", e.target.checked);
  });
})();
