// Label the existing outbox without changing delivery, withdrawal, or the upstream rendering functions.
"use strict";
(() => {
  const outbox = document.getElementById("outbox");
  if (!outbox) return;
  function update() {
    for (const row of outbox.querySelectorAll(".queued")) {
      const mode = row.dataset.mode;
      const lead = row.querySelector(".queue-lead");
      if (!lead) continue;
      const { text: translate } = FreehandRecentSessions;
      const labels = mode === "steer"
        ? ["This turn", "For the current turn: waiting for the model to read it; not necessarily immediate."]
        : mode === "queue"
          ? ["Next turn", "For the next turn: sent after the current turn finishes."]
          : ["Waiting to send", "Waiting to be sent; the service did not provide a message mode."];
      const title = translate(labels[1]);
      row.dataset.messageModeLabel = mode === "steer" || mode === "queue" ? mode : "unknown";
      let text = lead.querySelector(".message-mode-label");
      if (!text) {
        // Keep the existing clock icon; replace only the generic 'Up next' text.
        for (const child of [...lead.childNodes]) if (child.nodeType === Node.TEXT_NODE) child.remove();
        text = document.createElement("span"); text.className = "message-mode-label"; lead.append(text);
      }
      const label = translate(labels[0]);
      if (text.textContent !== label) text.textContent = label;
      if (lead.title !== title) lead.title = title;
    }
  }
  // SSE, reconnects and queue expansion all reuse the same outbox, including hidden rows.
  new MutationObserver(update).observe(outbox, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["data-mode"],
  });
  addEventListener("freehand-language", update);
  update();
})();
