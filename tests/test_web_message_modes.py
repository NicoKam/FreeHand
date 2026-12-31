"""Visible message-mode labels on the existing outbox; no model calls."""
from __future__ import annotations

import json

import pytest

import browser_ui as ui
import test_web_timeline as timeline

page = timeline.page


def draw(page, entries):
    page.eval(f"syncWaiting({{queued_messages:{json.dumps(entries)}}})")
    page.wait_for(f"document.querySelectorAll('#outbox .message-mode-label').length === {len(entries)}")


def language(page, tag):
    page.eval(f"freehandLanguage({json.dumps('zh' if tag == 'zh-CN' else tag)})")


@pytest.mark.parametrize("tag,expected", [
    ("zh-CN", ["当前轮补充", "等待发送", "下一轮队列"]), ("en", ["This turn", "Waiting to send", "Next turn"]),
])
def test_mixed_messages_have_distinct_labels_and_keep_icons(page, tag, expected):
    language(page, tag)
    draw(page, [{"id": "q", "text": "queued", "mode": "queue"},
                {"id": "s", "text": "steering", "mode": "steer"}, {"id": "old", "text": "legacy"}])
    assert page.eval("[...document.querySelectorAll('#outbox .message-mode-label')].map(n=>n.textContent)") == expected
    assert page.eval("document.querySelectorAll('#outbox .queue-lead .i').length") == 3
    assert page.eval("[...document.querySelectorAll('#outbox .queue-lead')]"
                     ".every(n=>!n.textContent.includes('Up next'))")
    assert page.eval("document.querySelector('[data-id=s] .queue-lead').title !== "
                     "document.querySelector('[data-id=q] .queue-lead').title")
    ui.click(page, ".queue-more")
    assert page.eval("[...document.querySelectorAll('#outbox .queue-lead')].every(n=>n.checkVisibility())")
    assert page.eval("document.querySelectorAll('#outbox .queue-preview').length") == 3


def test_language_switch_refresh_and_unknown_mode(page):
    language(page, "en")
    entries = [{"id": "s", "text": "same", "mode": "steer"}, {"id": "q", "text": "same", "mode": "queue"}]
    draw(page, entries)
    language(page, "zh-CN")
    page.wait_for("document.querySelector('.message-mode-label').textContent === '当前轮补充'")
    draw(page, entries)
    assert page.eval("document.querySelectorAll('.message-mode-label').length") == 2
    page.eval("document.querySelector('[data-id=s]').dataset.mode='queue'")
    page.wait_for("document.querySelector('[data-id=s] .message-mode-label').textContent === '下一轮队列'")
    draw(page, [{"id": "legacy", "text": "old"}])
    assert page.eval("document.querySelector('.message-mode-label').textContent") == "等待发送"
    draw(page, [])
    assert page.eval("document.querySelectorAll('.message-mode-label').length") == 0


@pytest.mark.parametrize("width", [390, 1000])
def test_labels_remain_visible_with_expansion_and_long_text(page, width):
    page.set_viewport(width, 700)
    language(page, "zh-CN")
    draw(page, [{"id": "s", "text": "补充说明 " * 20 + "\n更多信息" * 50, "mode": "steer"},
                {"id": "q", "text": "下一轮任务", "mode": "queue"}])
    assert page.eval("document.querySelector('.queue-preview').clientWidth > 100")
    ui.click(page, ".queue-more")
    assert page.eval("[...document.querySelectorAll('.queue-lead')].every(n=>n.checkVisibility())")
    ui.click(page, "#outbox summary")
    assert page.eval("document.querySelector('#outbox details').open")
    assert page.eval("$('outbox').scrollWidth <= $('outbox').clientWidth")
    assert page.eval("document.querySelectorAll('#outbox .message-mode-label').length") == 2
    ui.click(page, "#outbox summary")
    ui.click(page, ".queue-more")
    assert page.eval("[...document.querySelectorAll('#outbox .queued')].filter(n=>!n.hidden).length") == 1
