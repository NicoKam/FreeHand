// A small adapter to Freehand's own pickers, state, and settings; no agent context or desktop changes.
"use strict";
(() => {
  const { Recent, preferences, indicator, relativeTime, text } = FreehandRecentSessions;
  const HISTORY = "freehand.recent-sessions.v1", PREFS = "freehand.recent-sessions.preferences";
  const shortcuts = { workspace: "Mod+Shift+O", modelPicker: "Mod+Shift+M" };
  const titles = { get workspace() { return text("Select workspace"); },
    get modelPicker() { return text("Switch model"); } };
  const recent = new Recent(recall(HISTORY, []), ids => keep(HISTORY, ids));
  let fullCatalog = null, refreshing = false, refreshAgain = false, overlay = null, previousFocus = null;
  let minuteTimer = null;
  const prefs = () => preferences(recall(PREFS, {}));
  function rows(data) {
    const result = new Map();
    for (const group of sessionGroups(data)) for (const row of group.sessions || []) {
      result.set(row.id, { ...row, workspace: group.name, updatedAt: row.updated * 1000,
        blank: !row.calls && !row.title?.trim() });
    }
    for (const row of [...(data?.pinned || []), ...(data?.activity || [])]) {
      if (!result.has(row.id)) result.set(row.id, { ...row, workspace: row.project,
        updatedAt: row.updated * 1000, blank: !row.calls && !row.title?.trim() });
    }
    return [...result.values()];
  }
  function sync() {
    if (!view.overview || !fullCatalog) return;
    const catalog = rows(fullCatalog);
    // The regular poll owns fresh status; fullCatalog adds older, off-page visits, not stale status.
    const fresh = new Map(rows(view.overview).map(row => [row.id, row]));
    for (let i = 0; i < catalog.length; i++) catalog[i] = fresh.get(catalog[i].id) || catalog[i];
    if (view.session && view.state?.id === view.session) {
      const at = catalog.findIndex(row => row.id === view.session);
      const current = { ...(catalog[at] || {}), id: view.session, title: view.state.title,
        workspace: catalog[at]?.workspace || (view.state.project ? projectName(view.state.project) : "Conversation"),
        archived: view.state.archived,
        blank: !view.state.items && !view.state.model_calls && !view.state.title?.trim() };
      if (at >= 0) catalog[at] = current; else if (current.blank && !current.archived) catalog.unshift(current);
    }
    recent.sync(catalog, view.session, prefs());
    render();
  }
  async function refresh() {
    if (!view.overview) return;
    if (refreshing) { refreshAgain = true; return; }
    refreshing = true;
    try {
      const query = new URLSearchParams({ projects: "1000000", all_no_project: "1" });
      const groups = view.overview.projects || [];
      // Ask the existing API for all visible projects, then their full lists, including off-page MRU entries.
      query.set("no_project", "1");
      const overview = view.overview.projects_total > groups.length ? await api(`/api/state?${query}`) : view.overview;
      query.set("all", (overview.projects || groups).map(group => group.path).filter(Boolean).join("\n"));
      fullCatalog = await api(`/api/state?${query}`);
      sync();
    } catch { /* A failed refresh leaves the last catalog usable and history intact. */ }
    finally {
      refreshing = false;
      if (refreshAgain) { refreshAgain = false; void refresh(); }
    }
  }
  function cancel() {
    recent.cancel();
    overlay?.remove(); overlay = null;
    clearInterval(minuteTimer); minuteTimer = null;
    if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true });
    previousFocus = null;
  }
  function choose(id) {
    sync(); // Archive or removal while the chooser is open invalidates the target before navigation.
    const target = recent.choose(id);
    if (!target) return;
    cancel();
    if (target !== view.session) void openSession(target).catch(error => toast(error.message));
  }
  function render() {
    if (!recent.opened) { if (overlay) cancel(); return; }
    if (!overlay) {
      previousFocus = document.activeElement;
      closeMenus();
      overlay = el("div", "recent-scrim");
      overlay.dataset.animations = String(prefs().animations);
      overlay.addEventListener("mousedown", event => { if (event.target === overlay) cancel(); });
      const card = el("section", "recent-card");
      card.setAttribute("role", "dialog"); card.setAttribute("aria-modal", "true");
      card.setAttribute("aria-label", text("Recent conversations")); card.tabIndex = -1;
      const head = el("header", "recent-head");
      head.append(el("b", "", text("Recent conversations")), el("kbd", "", "Ctrl+Tab"));
      const list = el("div", "recent-list"); list.setAttribute("role", "listbox");
      list.setAttribute("aria-label", text("Recent conversations"));
      card.append(head, list, el("footer", "recent-foot",
        text("Tab next \u00b7 Shift+Tab previous \u00b7 Release Ctrl to switch \u00b7 Esc cancel")));
      overlay.append(card); document.body.append(overlay); card.focus({ preventScroll: true });
      minuteTimer = setInterval(render, 60000);
    }
    const list = overlay.querySelector(".recent-list");
    list.replaceChildren();
    recent.rows.forEach((row, index) => {
      const button = el("button", "recent-row"); button.type = "button"; button.tabIndex = -1;
      button.setAttribute("role", "option"); button.setAttribute("aria-selected", String(index === recent.index));
      button.dataset.id = row.id;
      const status = indicator({ question: liveRow(row) ? view.state.questions?.length > 0 : row.question_count > 0,
        running: rowBusy(row), unread: unreadRow(row) });
      const dot = el("span", "recent-dot"); dot.dataset.state = status.state;
      dot.setAttribute("role", "img"); dot.setAttribute("aria-label", status.label); dot.title = status.label;
      const copy = el("span", "recent-copy"), time = el("span", "", relativeTime(row.updatedAt));
      if (Number.isFinite(row.updatedAt)) time.title = new Date(row.updatedAt).toLocaleString();
      const meta = el("span", "recent-meta");
      if (row.workspace) meta.append(el("span", "", `${row.workspace} · `));
      meta.append(time); copy.append(el("span", "recent-title", row.title?.trim() || text("New conversation")), meta);
      button.append(dot, copy);
      if (row.id === recent.current) button.append(el("span", "recent-badge", text("Current")));
      button.addEventListener("mousedown", event => {
        if (event.button !== 0 && !(event.button === 2 && event.ctrlKey)) return;
        event.preventDefault(); event.stopPropagation(); choose(row.id);
      });
      button.addEventListener("contextmenu", event => {
        event.preventDefault(); event.stopPropagation(); if (event.ctrlKey) choose(row.id);
      });
      button.addEventListener("click", event => { event.preventDefault(); choose(row.id); });
      list.append(button);
    });
    list.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }
  const actions = {
    workspace() { if (!view.session) document.querySelector("#log .welcome .where")?.click(); },
    modelPicker() { $("model")?.click(); },
  };
  function settings(body) {
    const heading = el("h3", "", text("Recent conversation switching"));
    const options = prefs();
    const field = (title, control) => {
      const row = el("label", "recent-setting"); row.append(el("span", "", title), control); body.append(row);
    };
    const save = () => { keep(PREFS, options); sync(); };
    body.append(heading, el("p", "lede",
      text("Ctrl+Tab / Ctrl+Shift+Tab switches recent conversations, ordered by visits.")));
    const limit = el("input"); limit.type = "number"; limit.min = "2"; limit.max = "50";
    limit.value = String(options.limit);
    limit.addEventListener("change", () => {
      options.limit = preferences({ limit: Number(limit.value) }).limit; limit.value = String(options.limit); save();
    });
    field(text("Maximum recent conversations"), limit);
    const days = el("select");
    for (const value of [1, 3, 7, 14, 30, 90, 0]) {
      const option = el("option", "", value ? text("$1 days", value) : text("No time limit"));
      option.value = String(value); days.append(option);
    }
    days.value = String(options.days);
    days.addEventListener("change", () => { options.days = Number(days.value); save(); });
    field(text("Recent time window"), days);
    const animations = el("input"); animations.type = "checkbox"; animations.checked = options.animations;
    animations.addEventListener("change", () => { options.animations = animations.checked; save(); });
    field(text("Enable animations (also respects reduced motion)"), animations);
  }
  window.freehandQuickSwitcher = { shortcuts, titles, actions, settings };
  addEventListener("freehand-state", sync);
  addEventListener("freehand-overview", () => { sync(); void refresh(); });
  addEventListener("storage", event => {
    if (event.key === PREFS) sync();
    if (event.key === HISTORY) { recent.history = new Recent(recall(HISTORY, [])).history; sync(); }
  });
  addEventListener("keydown", event => {
    if (event.altKey || event.metaKey || event.isComposing || event.keyCode === 229 || event.defaultPrevented) return;
    if (!recent.opened && (document.querySelector('dialog[open], [role="dialog"], [aria-modal="true"]')
      || event.target.closest?.(".termdock"))) return;
    if (event.key === "Tab" && (event.ctrlKey || recent.opened)) {
      event.preventDefault(); event.stopImmediatePropagation();
      if (recent.opened) recent.move(event.shiftKey ? -1 : 1);
      else { sync(); recent.open(event.shiftKey); void refresh(); }
      render();
    } else if (recent.opened && ["Escape", "Enter", "ArrowDown", "ArrowUp", "PageDown", "PageUp"].includes(event.key)) {
      event.preventDefault(); event.stopImmediatePropagation();
      if (event.key === "Escape") cancel();
      else if (event.key === "Enter") choose(recent.rows[recent.index]?.id);
      else { recent.move(["ArrowUp", "PageUp"].includes(event.key) ? -1 : 1); render(); }
    }
  }, true);
  addEventListener("keyup", event => {
    if (event.key === "Control" && recent.opened) choose(recent.rows[recent.index]?.id);
  }, true);
  addEventListener("blur", cancel);
  sync(); void refresh();
})();
