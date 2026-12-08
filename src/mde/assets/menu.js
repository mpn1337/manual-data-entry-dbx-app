(function () {
  // Dash's html components can't set `popover`/`command` attributes, so promote the menu markup after render.
  const hasInvokers = "commandForElement" in HTMLButtonElement.prototype;
  const hasAnchors = CSS.supports("position-area", "block-end");

  const visibleItems = (menu) =>
    Array.from(menu.querySelectorAll("button:not(:disabled)")).filter((b) => b.offsetParent);

  function promote() {
    document.querySelectorAll("[data-menu]:not([popover])").forEach((menu) => {
      const trigger = document.querySelector(`[data-menu-trigger="${menu.dataset.menu}"]`);
      if (!trigger) return;
      menu.id = menu.dataset.menu;
      menu.setAttribute("popover", "auto");
      trigger.setAttribute("aria-expanded", "false");

      if (hasInvokers) {
        trigger.setAttribute("commandfor", menu.id);
        trigger.setAttribute("command", "toggle-popover");
      } else {
        trigger.addEventListener("click", () => menu.togglePopover());
      }

      menu.addEventListener("beforetoggle", (e) => {
        if (e.newState !== "open" || hasAnchors) return;
        const r = trigger.getBoundingClientRect();
        Object.assign(menu.style, { position: "fixed", inset: "auto", insetBlockStart: `${r.bottom + 4}px`, insetInlineStart: `${r.left}px` });
      });
      menu.addEventListener("toggle", (e) => {
        trigger.setAttribute("aria-expanded", String(e.newState === "open"));
        if (e.newState === "open" && trigger.matches(":focus-visible")) visibleItems(menu)[0]?.focus();
      });
      menu.addEventListener("click", (e) => {
        if (e.target.closest("button")) menu.hidePopover();
      });
      menu.addEventListener("keydown", (e) => {
        const items = visibleItems(menu);
        const i = items.indexOf(document.activeElement);
        const move = { ArrowDown: i + 1, ArrowUp: i < 0 ? items.length - 1 : i - 1, Home: 0, End: items.length - 1 }[e.key];
        if (move === undefined || !items.length) return;
        e.preventDefault();
        items[(move + items.length) % items.length].focus();
      });
    });
  }
  new MutationObserver(promote).observe(document.documentElement, { childList: true, subtree: true });
  promote();
})();
