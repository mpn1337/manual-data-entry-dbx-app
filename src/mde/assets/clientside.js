window.dash_clientside = Object.assign({}, window.dash_clientside, {
  mde: {
    // Warn before leaving the page while there are unsaved changes.
    guardUnload: function (count) {
      window.onbeforeunload = count > 0
        ? function (e) { e.preventDefault(); e.returnValue = ""; return ""; }
        : null;
      return window.dash_clientside.no_update;
    },
  },
});
