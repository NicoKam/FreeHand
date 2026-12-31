// Label the existing outbox without changing delivery, withdrawal, or the upstream rendering functions.
"use strict";
(() => {
  const outbox = document.getElementById("outbox");
  if (!outbox) return;
  function update() {
    const chinese = document.documentElement.lang === "zh-CN";
    for (const row of outbox.querySelectorAll(".queued")) {
      const mode = row.dataset.mode;
      const lead = row.querySelector(".queue-lead");
      if (!lead) continue;
      const labels = mode === "steer"
        ? ["当前轮补充", "This turn", "补充当前轮：等待模型读取，不保证立即生效。",
          "For the current turn: waiting for the model to read it; not necessarily immediate."]
        : mode === "queue"
          ? ["下一轮队列", "Next turn", "下一轮队列：当前轮结束后发送。",
            "For the next turn: sent after the current turn finishes."]
          : ["等待发送", "Pending", "等待发送；当前服务未提供消息类型。",
            "Waiting to be sent; the service did not provide a message mode."];
      const title = labels[chinese ? 2 : 3];
      row.dataset.messageModeLabel = mode === "steer" || mode === "queue" ? mode : "unknown";
      let text = lead.querySelector(".message-mode-label");
      if (!text) {
        // Keep the existing clock icon; replace only the generic 'Up next' text.
        for (const child of [...lead.childNodes]) if (child.nodeType === Node.TEXT_NODE) child.remove();
        text = document.createElement("span"); text.className = "message-mode-label"; lead.append(text);
      }
      const label = labels[chinese ? 0 : 1];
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
