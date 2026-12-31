# Quick switching

This fork adds three keyboard actions without replacing Freehand's existing pickers.

| Action | Default shortcut | Where it works |
| --- | --- | --- |
| Open the workspace picker | Cmd+Shift+O (macOS), Ctrl+Shift+O (elsewhere) | New conversation page |
| Open the model picker | Cmd+Shift+M (macOS), Ctrl+Shift+M (elsewhere) | Composer, including existing chats |
| Switch recent conversations | Ctrl+Tab / Ctrl+Shift+Tab (all platforms) | Outside dialogs and terminal input |

The workspace chip appears once a model connection is configured. Its shortcut clicks that existing chip, so it has
exactly the same project choices, search and positioning as a mouse click. The model shortcut likewise clicks the
existing model button. Neither action creates an additional modal.

## Settings

Open **Settings → Shortcuts** to change the workspace and model shortcuts alongside the built-in shortcuts.
The existing rules for duplicate, editing and system shortcuts apply. **Restore defaults** resets these bindings too.
These two actions are page shortcuts, not additional Electron menu items.

The same page also contains recent-conversation preferences:

- Maximum history: 2–50 conversations, default 12.
- Age window: 1, 3, 7, 14, 30 or 90 days, or unlimited; default 7 days.
- Animation toggle, enabled by default. The system's reduced-motion preference always takes precedence.

History and preferences are stored locally in this browser profile, using separate `freehand.recent-sessions.*` keys.
Storage being unavailable does not prevent navigation within the page.

## Recent conversations

Hold **Control** and press **Tab** to select the next conversation, or **Shift+Tab** for the previous one. Continue
pressing Tab to cycle, then release Control to switch. Arrow Up/Down and Page Up/Down also move one row. Enter commits;
Escape, clicking the backdrop or losing window focus cancels. Clicking a row commits immediately, including macOS
Control-click, and releasing Control afterward does not switch again.

Rows use most-recently-visited order, with spare slots filled by the most recently updated eligible conversations.
An existing conversation is the navigation anchor; from the new-conversation page, selection starts at the first
(or last, in reverse) row. The current empty conversation is retained at the front, but other empty conversations,
archived conversations and conversations outside the visible workspace catalog are excluded. The current conversation
is exempt from the age cutoff. Deleted and stale history IDs are pruned only after a complete catalog is available,
so an old visit outside the sidebar's first page is not discarded by the initial partial overview.

Rows show title, workspace, relative update time, a current-conversation badge and an accessible status indicator.
Status uses Freehand's existing live state and viewer-owned unread tracking: pending question first, then running,
then unread completion, then idle. The chooser updates as the regular overview and live chat state change, retaining
the selected ID when possible and rejecting removed or archived mouse targets before navigation.

### Host-specific differences from the DSH plugin

Freehand does not expose DSH's approval/plan-review classifications or direct-subagent status catalog. The adapter
therefore shows Freehand's native pending questions and running/elsewhere state rather than inventing those statuses.
The independent status policy supports child-running precedence, but no child catalog is fabricated by the adapter.

## Keeping upstream merges small

Implementation lives in `web/recent-sessions.js` (navigation policy),
`web/quick-switcher.js` (page adapter and settings),
and `web/quick-switcher.css`. Existing files only load these assets, publish an overview event, and allow the workbench
shortcut defaults, labels, actions and settings body to include this extension. Native shortcut synchronization filters
out the extension-only IDs. No server API, runtime, desktop implementation or dependency is changed.

Run from the source checkout with `uv run freehand web`. An already installed desktop application's bundled assets
are not changed by this checkout; use this source server or rebuild the desktop separately.

Tests: `uv run --extra dev pytest -q tests/test_web_quick_switcher.py --require-browser`.

## Visible message modes

The existing outbox now distinguishes **This turn** (Enter, steer) from **Next turn** (Cmd/Ctrl+Enter, queue).
In Chinese these labels are **当前轮补充** and **下一轮队列**. Every row retains its type when the list is expanded;
hover the label for the delivery-timing explanation. This-turn delivery is not guaranteed to be immediate.
Legacy services that omit the mode show **Waiting to send**, rather than guessing a delivery mode.

This display-only extension lives in `web/message-modes.js` and `web/message-modes.css`, observes the existing outbox
and follows language changes. It does not change the server queues, send shortcuts, model input or withdrawal behavior.

Extension labels use the existing English/Chinese source catalog and shared translation helper. Other language packs
reuse existing translations where available; the newly introduced keys use English fallbacks pending translation.
