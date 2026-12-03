// Stand-in for the extension APIs so the pages render with demo data in a
// plain browser tab (used only by make.sh to take the README screenshots).
(function () {
  const D = window.DEMO;
  const noop = async () => {};
  const ev = { addListener() {}, removeListener() {} };
  const mock = {
    storage: {
      local: {
        get: async () => ({ dedupeWindows: true, dedupeNewTabs: true, ignoreHash: false, ignoreQuery: false, closedCount: 37 }),
        set: noop,
      },
      session: { get: async () => ({}), set: noop },
    },
    runtime: {
      sendMessage: async (m) => (m.type === "listDuplicates" ? D.dups : { closed: 0 }),
      sendNativeMessage: async () => D.lost,
      getURL: (p) => p,
    },
    tabs: { query: async () => D.openTabs, create: noop, update: async () => ({ windowId: 1 }), discard: noop, onUpdated: ev },
    windows: { create: async () => ({ id: 1, tabs: [{ id: 1 }] }), update: noop },
    identity: { getProfileUserInfo: async () => ({ email: "you@example.com" }) },
  };
  Object.defineProperty(window, "chrome", { value: mock, configurable: true, writable: true });

  // Page-specific touches so each screenshot shows the feature in use.
  window.addEventListener("load", () => {
    const page = location.pathname.split("/").pop();
    if (page === "restore.html") {
      const file = new File([JSON.stringify(D.snapshot)], "2026-12-03_09-00-00.json");
      window.load(file).then(() => {
        document.getElementById("selMissing").click();
      });
    }
    if (page === "lost.html") {
      setTimeout(() => {
        const first = document.querySelector(".page details");
        if (first) first.open = true;
        document.querySelectorAll("input.pick").forEach((c, i) => { if (i < 2) c.checked = true; });
        document.querySelector("input.pick")?.dispatchEvent(new Event("change"));
      }, 200);
    }
  });
})();
