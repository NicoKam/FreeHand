// Navigation policy stays independent of the page and can be exercised without a browser.
"use strict";
const FreehandRecentSessions = (() => {
  function text(key, ...values) {
    const translated = globalThis.freehandI18n?.translate(key) || key;
    return translated.replace(/\$(\d+)/g, (_, index) => String(values[Number(index) - 1] ?? ""));
  }
  const defaults = { limit: 12, days: 7, animations: true };
  function preferences(value = {}) {
    return { limit: Number.isInteger(value.limit) ? Math.max(2, Math.min(50, value.limit)) : defaults.limit,
      days: [0, 1, 3, 7, 14, 30, 90].includes(value.days) ? value.days : defaults.days,
      animations: value.animations !== false };
  }
  class Recent {
    constructor(history = [], save = () => {}) {
      this.history = Array.isArray(history) ? [...new Set(history.filter(id => typeof id === "string" && id))] : [];
      this.save = save;
      this.rows = [];
      this.current = null;
      this.lastActive = null;
      this.opened = false;
      this.index = 0;
    }
    sync(catalog, current, options = {}, now = Date.now()) {
      if (!Array.isArray(catalog)) return; // An initial or reconnect catalog cannot erase restored history.
      const prefs = preferences(options), byId = new Map(catalog.map(row => [row.id, row]));
      const eligible = row => row && !row.archived && !row.detached && !row.parentId
        && (!row.blank || row.id === current)
        && (row.id === current || !prefs.days || Number.isFinite(row.updatedAt)
          && row.updatedAt >= now - prefs.days * 86400000);
      const selected = this.rows[this.index]?.id;
      const previous = this.history.join("\n");
      this.history = this.history.filter(id => eligible(byId.get(id))).slice(0, prefs.limit);
      if (current && current !== this.lastActive && eligible(byId.get(current))) {
        this.history = [current, ...this.history.filter(id => id !== current)].slice(0, prefs.limit);
      }
      this.lastActive = current;
      const recent = catalog.filter(row => !row.blank && eligible(row))
        .sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0)).map(row => row.id);
      this.history = [...new Set([...this.history, ...recent])].slice(0, prefs.limit);
      if (previous !== this.history.join("\n")) this.save(this.history);
      const ids = byId.get(current)?.blank ? [current, ...this.history.filter(id => id !== current)] : this.history;
      this.rows = ids.filter(id => eligible(byId.get(id))).map(id => byId.get(id));
      this.current = current;
      if (this.opened) {
        const at = this.rows.findIndex(row => row.id === selected);
        this.index = at >= 0 ? at : Math.min(this.index, this.rows.length - 1);
        if (!this.rows.length) this.cancel();
      }
    }
    open(backwards = false) {
      const at = this.rows.findIndex(row => row.id === this.current);
      if (!this.rows.length || this.rows.length === 1 && at >= 0) return false;
      this.index = at < 0 ? (backwards ? this.rows.length - 1 : 0)
        : (at + (backwards ? -1 : 1) + this.rows.length) % this.rows.length;
      this.opened = true;
      return true;
    }
    move(delta) {
      if (this.opened && this.rows.length) this.index = (this.index + delta + this.rows.length) % this.rows.length;
    }
    cancel() { this.opened = false; }
    choose(id = this.rows[this.index]?.id) {
      if (!this.opened || !this.rows.some(row => row.id === id)) return null;
      this.cancel(); // Releasing Control after a mouse selection must not navigate twice.
      this.history = [id, ...this.history.filter(item => item !== id)];
      this.save(this.history);
      return id;
    }
  }
  function indicator({ question = false, running = false, children = 0, unread = false } = {}) {
    const childLabel = children > 0 ? text("$1 subagents running", children) : "";
    const state = question ? "warning" : running || children > 0 ? "running" : unread ? "unread" : "idle";
    const primary = question ? text("Waiting for answer") : running ? text("Running")
      : childLabel || (unread ? text("Completed, unread") : text("Idle"));
    return { state, label: childLabel && primary !== childLabel ? `${primary} · ${childLabel}` : primary };
  }
  function relativeTime(at, now = Date.now()) {
    if (!Number.isFinite(at) || !Number.isFinite(new Date(at).getTime())) return "";
    const minutes = Math.floor(Math.max(0, now - at) / 60000);
    return minutes < 1 ? text("Just now")
      : minutes < 60 ? text("$1 minutes ago", minutes)
      : minutes < 1440 ? text("$1 hours ago", Math.floor(minutes / 60)) : text("$1 days ago", Math.floor(minutes / 1440));
  }
  return { Recent, defaults, preferences, indicator, relativeTime, text };
})();
