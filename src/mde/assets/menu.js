(function () {
  // Dash's html components can't set `popover`/`command` attributes, so promote the menu markup after render.
  function promote() {
    document.querySelectorAll("[data-menu]:not([popover])").forEach((menu) => {
      const trigger = document.querySelector(`[data-menu-trigger="${menu.dataset.menu}"]`);
      if (!trigger) return;
      menu.id = menu.dataset.menu;
      menu.setAttribute("popover", "auto");
      trigger.setAttribute("commandfor", menu.id);
      trigger.setAttribute("command", "toggle-popover");
      trigger.setAttribute("aria-expanded", "false");
      menu.addEventListener("toggle", (e) => trigger.setAttribute("aria-expanded", String(e.newState === "open")));
      menu.addEventListener("click", (e) => {
        if (e.target.closest("button")) menu.hidePopover();
      });
      menu.addEventListener("keydown", (e) => {
        const items = Array.from(menu.querySelectorAll("button:not(:disabled)")).filter((b) => b.offsetParent);
        const i = items.indexOf(document.activeElement);
        const move = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: items.length - 1 }[e.key];
        if (move === undefined) return;
        e.preventDefault();
        items[(move + items.length) % items.length]?.focus();
      });
      menu.addEventListener("toggle", (e) => {
        if (e.newState === "open" && trigger.matches(":focus-visible")) menu.querySelector("button")?.focus();
      });
    });
  }
  new MutationObserver(promote).observe(document.documentElement, { childList: true, subtree: true });
  promote();
})();
