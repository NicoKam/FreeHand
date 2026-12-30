"""The composer's complete branch list is searchable without sending a message or changing worktree semantics."""
from __future__ import annotations

import json

import pytest

from browser_ui import click, key, review_screenshots
from test_gitflow import many_branches, repo
import test_web_e2e as e2e
import test_workbench as wb
from test_web_workbench import start

client = wb.client
chrome_page = e2e.chrome_page
CHIP = "#composer .chip.branch"
SEARCH = ".branches-menu input[type=search]"
LONG_BRANCH = "feature/" + "-".join(["wide-window"] * 8)


def search(page, text):
    click(page, SEARCH)
    page.eval(f"document.querySelector({json.dumps(SEARCH)}).select()")
    page.call("Input.insertText", {"text": text})


def start_picker(page, client, existing):
    sid = wb.create(client)
    start(page, client, sid)
    if not existing:
        page.eval(f"openFolder({json.dumps(str(client.hub.cwd))})")
        page.wait_for("!view.session && Boolean(view.cwd)")
    page.eval("freehandPanels.refresh({pr:false})")
    return sid


def open_picker(page):
    click(page, CHIP)
    page.wait_for("Boolean(document.querySelector('.pop'))")


def in_view(page):
    return page.eval("(() => { const r = document.querySelector('.pop').getBoundingClientRect(); "
                     "return r.left >= 8 && r.top >= 8 && r.right <= innerWidth - 8 "
                     "&& r.bottom <= innerHeight - 8; })()")


def branch_heights(page, branch):
    page.wait_for(f"document.querySelector('{CHIP}').textContent === {json.dumps(branch)}")
    assert page.eval(f"!document.querySelector('{CHIP}').closest('.bar')")
    root = page.call("DOM.getDocument")["root"]["nodeId"]
    chip = page.call("DOM.querySelector", {"nodeId": root, "selector": CHIP})["nodeId"]
    tree = page.call("Accessibility.getPartialAXTree", {"nodeId": chip, "fetchRelatives": False})
    assert tree["nodes"][0]["name"]["value"] == branch
    heights = {}
    for width in (360, 480, 768, 1280, 1366):
        page.set_viewport(width, 800)
        layout = page.eval("""(() => {
          const chip = document.querySelector('#composer .chip.branch'), label = chip.querySelector('span');
          const text = document.createRange();
          text.selectNodeContents(label);
          const controls = [input, $('attach'), $('model'), $('send'), chip];
          const rect = n => n.getBoundingClientRect();
          const fits = (n, box) => {
            const r = rect(n);
            return r.width > 0 && r.height > 0 && r.left >= box.left && r.right <= box.right &&
              r.top >= box.top && r.bottom <= box.bottom && n.scrollWidth <= n.clientWidth;
          };
          const [field, attach, model, send, branch] = controls.map(rect);
          const bar = rect(document.querySelector('#composer .bar')), form = rect($('composer'));
          const hint = $('hint'), bounds = rect(hint);
          return {
            row: attach.right <= model.left && model.right <= send.left && send.right <= bar.right,
            below: field.bottom <= bar.top && bar.bottom <= branch.top && branch.bottom <= form.bottom,
            height: chip.offsetHeight,
            singleLine: new Set([...text.getClientRects()].map(r => r.top)).size === 1,
            hint: hint.innerText === `Enter sends · ${MOD}Enter queues · Shift+Enter new line`,
            readable: bounds.top >= form.bottom && bounds.bottom <= innerHeight &&
              bounds.left >= 0 && bounds.right <= innerWidth && hint.scrollWidth <= hint.clientWidth &&
              hint.scrollHeight <= hint.clientHeight && [...hint.children].every(n => fits(n, bounds)),
            fits: controls.every(n => fits(n, form)) && document.documentElement.scrollWidth <= innerWidth
          };
        })()""")
        assert all(layout.values()), (width, branch, layout)
        heights[width] = layout["height"]
    return heights


def test_branch_below_composer_controls_leaves_keyboard_hint_readable(client, chrome_page):
    cwd, page = client.hub.cwd, chrome_page
    repo(cwd)
    start_picker(page, client, existing=True)
    short = branch_heights(page, "main")
    wb.git(cwd, "switch", "-c", LONG_BRANCH)
    page.eval("freehandPanels.refresh({pr:false})")
    assert branch_heights(page, LONG_BRANCH) == short
    assert not page.exceptions


@pytest.mark.parametrize("existing", [False, True], ids=["new-worktree", "switch"])
def test_all_branches_can_be_searched_and_main_selected(client, chrome_page, existing):
    cwd, page = client.hub.cwd, chrome_page
    branches = many_branches(cwd)
    sid = start_picker(page, client, existing)
    click(page, "#input")
    page.call("Input.insertText", {"text": "Keep this draft"})
    open_picker(page)
    assert page.eval("[...document.querySelectorAll('.branch-list button')].map(b => b.title)") == branches[1:]
    assert page.eval("document.activeElement.matches('.branches-menu input')")
    assert in_view(page)
    assert page.eval("(() => { const l = document.querySelector('.branch-list'); "
                     "return l.scrollHeight > l.clientHeight; })()")
    if not existing:
        # where the conversation works now is ticked at the end of its row, as a choice is in every menu
        assert page.eval("[...document.querySelectorAll('.branches-menu [aria-current]')].map(b => "
                         "[b.textContent, b.getAttribute('aria-current'), Boolean(b.querySelector('.menu-tick svg'))])"
                         ) == [["Local · feature/000", "true", True]]
    review_screenshots(page, "branches-switch" if existing else "branches-worktree")
    key(page, "ArrowUp")
    assert page.eval("document.activeElement.title") == "main"
    key(page, "Home")
    assert page.eval("document.activeElement.title") == "feature/001"
    key(page, "End")
    assert page.eval("document.activeElement.title") == "main"
    search(page, "URE/20")
    assert page.eval("[...document.querySelectorAll('.branch-list button')].map(b => b.title)") == branches[200:205]
    search(page, "")
    assert page.eval("document.querySelectorAll('.branch-list button').length") == 205
    search(page, "no-such-branch")
    assert page.eval("document.querySelector('.branch-list').textContent") == "No branches match"
    key(page, "Enter")
    assert page.eval("Boolean(document.querySelector('.branches-menu')) && !dialog.open")
    assert wb.git(cwd, "branch", "--show-current").strip() == "feature/000"
    search(page, " MAiN ")
    assert page.eval("[...document.querySelectorAll('.branch-list button')].map(b => b.title)") == ["main"]
    assert in_view(page)
    # Confirming an IME candidate must not switch branches or open the worktree dialog.
    page.eval("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', "
              "{key:'Enter', keyCode:229, bubbles:true}))")
    assert page.eval("Boolean(document.querySelector('.branches-menu')) && !dialog.open")
    if existing:
        click(page, ".branch-list button")
    else:
        key(page, "Enter")
    if existing:
        page.wait_for("document.querySelector('#composer .chip.branch').textContent === 'main'")
        assert wb.git(cwd, "branch", "--show-current").strip() == "main"
    else:
        page.wait_for("dialog.open")
        assert "from main" in page.eval("dialog.textContent")
        page.eval("dialog.querySelector('input').select()")
        page.call("Input.insertText", {"text": "freehand/from-main"})
        key(page, "Enter")
        page.wait_for("view.nextWorktree?.base === 'main' && !dialog.open")
        open_picker(page)
        assert page.eval("(() => { const b = document.querySelector('.branches-menu [aria-current]'); "
                         "return [b.getAttribute('aria-current'), Boolean(b.querySelector('.menu-tick svg'))]; })()"
                         ) == ["false", False]
        key(page, "Escape")
        assert page.eval("freehandNewSession()") == {"worktree": {"branch": "freehand/from-main", "base": "main"}}
        assert wb.git(cwd, "branch", "--show-current").strip() == "feature/000"
        open_picker(page)
        click(page, ".branch-before button")  # The Local action remains available after choosing a worktree.
        assert page.eval("freehandNewSession()") == {}
    assert page.eval("input.value") == "Keep this draft"
    assert client.hub.controller(sid).agent.meta["model_calls"] == 0
    assert not page.exceptions


def test_branch_picker_tab_order_activation_and_focus_return(client, chrome_page):
    page = chrome_page
    repo(client.hub.cwd)
    start_picker(page, client, existing=True)
    click(page, "#input")
    for selector in ("#attach", "#model", "#send", CHIP):
        key(page, "Tab")
        assert page.eval(f"document.activeElement.matches('{selector}')"), selector
    for trigger in ("Enter", " "):
        key(page, trigger)
        assert page.eval(f"document.activeElement.matches('{SEARCH}')")
        assert page.eval("document.activeElement.getAttribute('aria-label')") == "Search branches"
        assert page.eval("document.querySelector('.branches-menu').getAttribute('aria-label')") == "Choose a branch"
        assert page.eval(f"document.querySelector('{CHIP}').getAttribute('aria-expanded')") == "true"
        key(page, "Escape")
        assert page.eval("!document.querySelector('.pop') && document.activeElement.matches('.chip.branch')"
                         " && document.activeElement.getAttribute('aria-expanded') === 'false'")
    assert not page.exceptions


def test_branch_picker_dismissal_search_reset_and_small_viewports(client, chrome_page):
    page = chrome_page
    many_branches(client.hub.cwd)
    start(page, client, wb.create(client))
    page.eval("freehandPanels.refresh({pr:false})")
    open_picker(page)
    search(page, "main")
    key(page, "Escape")
    assert page.eval("!document.querySelector('.pop') && document.activeElement.matches('.chip.branch')")
    open_picker(page)
    assert page.eval("document.querySelectorAll('.branch-list button').length") == 205
    assert page.eval("document.querySelector('.branches-menu input').value") == ""
    click(page, CHIP)
    assert page.eval("!document.querySelector('.pop')")
    open_picker(page)
    click(page, "#input")
    assert page.eval("!document.querySelector('.pop') && document.activeElement === input")
    open_picker(page)
    key(page, "Tab", 8)
    assert page.eval("!document.querySelector('.pop') && document.activeElement.matches('.chip.branch')")
    open_picker(page)
    page.set_viewport(390, 600)
    assert page.eval("!document.querySelector('.pop')")
    for existing in (True, False):
        if not existing:
            page.eval(f"openFolder({json.dumps(str(client.hub.cwd))})")
            page.eval("freehandPanels.refresh({pr:false})")
        for width, height in ((390, 600), (640, 360)):
            page.set_viewport(width, height)
            open_picker(page)
            assert in_view(page)
            key(page, "ArrowUp")
            assert page.eval("document.activeElement.title") == "main"
            search(page, "main")
            assert in_view(page)
            review_screenshots(page, f"branches-{existing}-{width}")
            key(page, "Escape")
    assert not page.exceptions


@pytest.mark.parametrize("existing", [False, True], ids=["new-worktree", "switch"])
def test_wrapped_branch_actions_leave_results_reachable_in_a_short_window(client, chrome_page, existing):
    page = chrome_page
    many_branches(client.hub.cwd)
    wb.git(client.hub.cwd, "branch", "-m", LONG_BRANCH)
    start_picker(page, client, existing)
    page.set_viewport(480, 320)
    open_picker(page)
    assert in_view(page)
    visible = """(item => {
      const r = item.getBoundingClientRect();
      return item.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
    })"""
    assert page.eval(f"{visible}(document.querySelector('.branch-list button'))")
    key(page, "ArrowUp")
    assert page.eval(f"document.activeElement.title === 'main' && {visible}(document.activeElement)")
    if existing:
        key(page, "Enter")
        page.wait_for(f"document.querySelector('{CHIP}').textContent === 'main'")
    else:
        click(page, ".branch-list button:last-child")
        page.wait_for("dialog.open")
        assert "from main" in page.eval("dialog.textContent")
    assert not page.exceptions


def test_only_current_branch_still_offers_actions_and_localized_search(client, chrome_page):
    page = chrome_page
    repo(client.hub.cwd)
    start(page, client, wb.create(client))
    page.eval("freehandPanels.refresh({pr:false})")
    page.eval("document.documentElement.lang = 'zh-CN'")
    open_picker(page)
    assert page.eval("document.querySelector('.branches-menu input').placeholder") == "搜索分支"
    assert page.eval("document.querySelector('.branch-list').textContent") == "没有其他分支"
    key(page, "ArrowDown")
    key(page, "Enter")
    assert page.eval("Boolean(document.querySelector('.branches-menu')) && !dialog.open")
    assert page.eval("document.querySelector('.branch-after').textContent") == "新建分支…打开 Git 面板"
    click(page, ".branch-after button")
    page.wait_for("dialog.open")
    assert "新建分支" in page.eval("dialog.textContent")
    assert not page.exceptions


def test_branch_names_are_not_translated_as_controls(client, chrome_page):
    cwd, page = client.hub.cwd, chrome_page
    repo(cwd)
    wb.git(cwd, 'checkout', '-b', 'Copy')
    wb.git(cwd, 'branch', 'Settings')
    start(page, client, wb.create(client))
    page.eval('freehandPanels.refresh({pr:false})')
    open_picker(page)
    page.eval("freehandLanguage('fr')")
    page.wait_for("document.documentElement.lang === 'fr'")
    assert page.eval(f"document.querySelector('{CHIP}').textContent") == 'Copy'
    assert 'Settings' in page.eval("[...document.querySelectorAll('.branch-list button')].map(b => b.title)")
