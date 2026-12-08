window.dash_clientside = Object.assign({}, window.dash_clientside, {
  mde: {
    // Warn before leaving the page while there are unsaved changes.
    guardUnload: function (count) {
      window.onbeforeunload = count > 0
        ? function (e) { e.preventDefault(); e.returnValue = ""; return ""; }
        : null;
      return window.dash_clientside.no_update;
    },
    // Open the history drawer as a light-dismiss top-layer popover (Esc and click-outside close it).
    openHistory: function () {
      const d = document.getElementById("history-dialog");
      if (!d) return window.dash_clientside.no_update;
      if (d.matches(":popover-open")) d.hidePopover();
      d.setAttribute("popover", "auto");
      d.showPopover();
      return window.dash_clientside.no_update;
    },
    closeImport: function () {
      const d = document.getElementById("import-dialog");
      if (d && d.open) d.close();
      return window.dash_clientside.no_update;
    },
    closeHistory: function () {
      const d = document.getElementById("history-dialog");
      if (d && d.matches(":popover-open")) d.hidePopover();
      return window.dash_clientside.no_update;
    },
  },
});
