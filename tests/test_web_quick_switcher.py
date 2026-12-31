"""Recent navigation policy and picker integration, using only local/fake sessions."""
from __future__ import annotations

import json

import browser_ui as ui
from test_web_panels import run
import test_web_timeline as timeline
import test_web_workbench as workbench

page = timeline.page
client = workbench.client
chrome_page = workbench.chrome_page


def policy(script):
    return run("(() => { const {Recent,preferences,indicator,relativeTime}=FreehandRecentSessions; "
               "const now=2000000000000; const row=(id,more={})=>({id,updatedAt:now,...more}); "
               + script + " })()", "recent-sessions.js")


def test_mru_validation_backfill_cutoff_and_current_blank():
    assert policy("const r=new Recent(['gone','b','b','old','archived','detached','child','blank']); "
                  "r.sync([row('a'),row('b'),row('old',{updatedAt:0}),row('archived',{archived:true}),"
                  "row('detached',{detached:true}),row('child',{parentId:'a'}),row('blank',{blank:true})],"
                  "'a',{},now); return r.history;") == ["a", "b"]
    assert policy("const r=new Recent(['b','a']); r.sync([row('a',{blank:true}),row('b')],'a',{},now); "
                  "return [r.rows.map(x=>x.id),r.open(),r.index];") == [["a", "b"], True, 1]
    assert policy("const r=new Recent(); r.sync([row('a'),row('old',{updatedAt:0})],'old',{},now); "
                  "return r.rows.map(x=>x.id);") == ["old", "a"]
    assert policy("const r=new Recent(['a']); r.sync(null,null); return r.history;") == ["a"]


def test_navigation_edges_wrap_cancel_and_single_commit():
    assert policy("const r=new Recent(); r.sync([row('a'),row('b'),row('c')],null,{},now); "
                  "r.open(true); const a=r.index; r.move(1); const b=r.index; "
                  "const id=r.choose(); return [a,b,id,r.choose(),r.opened];") == [2, 0, "a", None, False]
    assert policy("const r=new Recent(['a','b','c']); r.sync([row('a'),row('b'),row('c')],'a',{},now); "
                  "r.open(true); const a=r.index; r.cancel(); return [a,r.choose(),r.history];") == [
                      2, None, ["a", "b", "c"]]
    assert policy("const r=new Recent(); r.sync([row('a')],'a',{},now); return r.open();") is False
    assert policy("const r=new Recent(); r.sync([row('a')],null,{},now); "
                  "return [r.open(),r.index];") == [True, 0]


def test_live_selection_survives_updates_and_removed_target_cannot_commit():
    assert policy("const r=new Recent(['a','b','c']); r.sync([row('a'),row('b'),row('c')],'a',{},now); "
                  "r.open(); r.sync([row('a'),row('b',{title:'changed'}),row('c')],'a',{},now); "
                  "const title=r.rows[r.index].title; r.sync([],null,{},now); "
                  "return [title,r.opened,r.choose('b')];") == ["changed", False, None]
    assert policy("const r=new Recent(['a','b','c']); r.sync([row('a'),row('b'),row('c')],'a',{},now); "
                  "r.open(); r.sync([row('a'),row('b',{archived:true}),row('c')],'a',{},now); "
                  "return [r.rows[r.index].id,r.choose('b')];") == ["c", None]


def test_preferences_limits_rolling_window_and_status_precedence():
    assert policy("return [preferences({limit:99,days:2}),preferences({limit:1,days:0,animations:false})];") == [
        {"limit": 50, "days": 7, "animations": True}, {"limit": 2, "days": 0, "animations": False}]
    assert policy("const r=new Recent(); const rows=[row('a'),row('b'),row('c')]; "
                  "r.sync(rows,null,{limit:2},now); const a=r.history; "
                  "r.sync(rows,null,{limit:2},now+8*86400000); return [a,r.history];") == [["a", "b"], []]
    assert policy("return [indicator({question:true,running:true,children:2,unread:true}),"
                  "indicator({children:1,unread:true}),indicator({unread:true}),indicator()];") == [
        {"state": "warning", "label": "Waiting for answer · 2 subagents running"},
        {"state": "running", "label": "1 subagents running"},
        {"state": "unread", "label": "Completed, unread"}, {"state": "idle", "label": "Idle"}]
    assert policy("return [relativeTime(NaN,now),relativeTime(now+1000,now),"
                  "relativeTime(now-3600000,now),relativeTime(now-86400000,now)];") == ["", "Just now", "1 hours ago", "1 days ago"]


def fake_catalog(page):
    page.eval("""window.switchCalls=[]; window.openSession=async id=>{switchCalls.push(id);view.session=id;};
        window.realPickerApi=api;
        api=async (path,...args)=>path.startsWith('/api/state?')?view.overview:realPickerApi(path,...args);
        const now=Date.now()/1000;
        view.session='a'; view.state={id:'a',title:'Alpha',items:2,model_calls:1,busy:false,questions:[]};
        view.overview={...view.overview,pinned:[],activity:[],projects:[],no_project:{path:null,name:'Conversation',
          sessions:[{id:'a',title:'Alpha',updated:now,calls:1},{id:'b',title:'Beta <script>',updated:now,calls:1},
            {id:'c',title:'Gamma',updated:now,calls:1,question_count:1}]}};
        dispatchEvent(new Event('freehand-overview'));
        $('input').focus();""")
    page.eval("new Promise(resolve=>setTimeout(resolve,100))")


def keydown(page, name, ctrl=False, shift=False):
    page.eval(f"window.dispatchEvent(new KeyboardEvent('keydown',{{key:{json.dumps(name)},"
              f"ctrlKey:{str(ctrl).lower()},shiftKey:{str(shift).lower()},cancelable:true}}))")


def test_recent_keyboard_focus_status_and_mouse_commit(page):
    fake_catalog(page)
    keydown(page, "Tab", ctrl=True)
    page.wait_for("Boolean(document.querySelector('.recent-card'))")
    assert page.eval("document.querySelector('.recent-row[aria-selected=true]').dataset.id") == "b"
    assert "Beta <script>" in page.eval("document.querySelector('.recent-card').textContent")
    assert page.eval("document.querySelector('.recent-card script') === null")
    assert page.eval("document.querySelector('[data-id=c] .recent-dot').dataset.state") == "warning"
    keydown(page, "PageDown")
    page.eval("window.dispatchEvent(new KeyboardEvent('keyup',{key:'Control'}))")
    assert page.eval("switchCalls") == ["c"]
    assert page.eval("document.querySelector('.recent-card') === null")
    assert page.eval("document.activeElement.id") == "input"
    keydown(page, "Tab", ctrl=True, shift=True)
    page.wait_for("Boolean(document.querySelector('.recent-card'))")
    page.eval("document.querySelector('[data-id=b]').dispatchEvent(new MouseEvent('contextmenu',"
              "{ctrlKey:true,bubbles:true,cancelable:true}));"
              "window.dispatchEvent(new KeyboardEvent('keyup',{key:'Control'}))")
    assert page.eval("switchCalls") == ["c", "b"]


def test_recent_cancel_blur_and_dialog_guard(page):
    fake_catalog(page)
    for cancel in ("Escape", "blur"):
        keydown(page, "Tab", ctrl=True)
        page.wait_for("Boolean(document.querySelector('.recent-card'))")
        if cancel == "blur":
            page.eval("window.dispatchEvent(new Event('blur'))")
        else:
            keydown(page, cancel)
        assert page.eval("document.querySelector('.recent-card') === null && switchCalls.length === 0")
    page.eval("$('dialog').showModal()")
    keydown(page, "Tab", ctrl=True)
    assert page.eval("document.querySelector('.recent-card') === null")
    page.eval("$('dialog').close()")


def test_existing_pickers_and_merged_shortcut_settings(page):
    page.eval("window.picked=[]; pickProject=anchor=>picked.push(['project',anchor.className]); "
              "pickModelAndEffort=()=>picked.push(['model']); view.overview.ready=true; "
              "log.replaceChildren(welcome()); $('input').focus();")
    ui.key(page, "O", modifiers=12)  # Command+Shift on macOS; chord also accepts Ctrl.
    assert page.eval("picked[0][0]") == "project"
    page.eval("view.session='chat'; view.state={id:'chat'}")
    ui.key(page, "M", modifiers=12)
    assert page.eval("picked[1][0]") == "model"
    ui.key(page, "O", modifiers=12)
    assert page.eval("picked.length") == 2
    page.eval("freehandLanguage('zh'); void openSettings('shortcuts')")
    page.wait_for("Boolean(document.querySelector('.recent-setting'))")
    assert "选择工作区" in page.eval("$('dialog').textContent")
    assert "切换模型" in page.eval("$('dialog').textContent")
    page.eval("const n=document.querySelector('.recent-setting input[type=number]'); "
              "n.value='20'; n.dispatchEvent(new Event('change'))")
    assert page.eval("JSON.parse(localStorage.getItem('freehand.recent-sessions.preferences')).limit") == 20
    page.eval("$('dialog').close()")


def test_real_dropdown_reuse_and_remapped_workspace_shortcut(page):
    page.eval("view.overview.ready=true; log.replaceChildren(welcome()); $('input').focus()")
    ui.key(page, "O", modifiers=10)
    page.wait_for("Boolean(document.querySelector('.projects-menu'))")
    assert page.eval("document.querySelector('.recent-card') === null")
    ui.key(page, "Escape")
    ui.key(page, "M", modifiers=10)
    page.wait_for("Boolean(document.querySelector('.pop.models'))")
    ui.key(page, "Escape")
    page.eval("void openSettings('shortcuts')")
    page.wait_for("Boolean(document.querySelector('[data-combo=\"Mod+Shift+O\"]'))")
    ui.click(page, '[data-combo="Mod+Shift+O"]')
    page.eval("document.dispatchEvent(new KeyboardEvent('keydown',{key:'9',code:'Digit9',altKey:true,"
              "bubbles:true,cancelable:true}))")
    assert page.eval("JSON.parse(localStorage.getItem('freehand.keybindings')).workspace") == "Alt+9"
    page.eval("$('dialog').close(); closeMenus(); $('input').focus()")
    ui.key(page, "O", modifiers=10)
    assert page.eval("document.querySelector('.projects-menu') === null")
    ui.key(page, "9", modifiers=1)
    page.wait_for("Boolean(document.querySelector('.projects-menu'))")


def test_recent_live_status_removal_blank_and_single_mouse_commit(page):
    fake_catalog(page)
    keydown(page, "Tab", ctrl=True)
    page.wait_for("Boolean(document.querySelector('.recent-card'))")
    page.eval("view.overview.no_project.sessions[1].busy=true; dispatchEvent(new Event('freehand-state'))")
    assert page.eval("document.querySelector('[data-id=b] .recent-dot').dataset.state") == "running"
    page.eval("view.overview.no_project.sessions[1].archived=true; dispatchEvent(new Event('freehand-state'))")
    assert page.eval("document.querySelector('[data-id=b]') === null")
    assert page.eval("document.querySelector('[aria-selected=true]').dataset.id") == "c"
    ui.click(page, '.recent-row[data-id=c]')
    page.eval("window.dispatchEvent(new KeyboardEvent('keyup',{key:'Control'}))")
    assert page.eval("switchCalls") == ["c"]
    page.eval("view.session='blank'; view.state={id:'blank',items:0,model_calls:0,title:'',questions:[]}; "
              "dispatchEvent(new Event('freehand-state'))")
    keydown(page, "Tab", ctrl=True)
    page.wait_for("Boolean(document.querySelector('[data-id=blank]'))")
    assert page.eval("document.querySelector('.recent-row').dataset.id") == "blank"
    keydown(page, "Escape")


def test_restored_mru_survives_off_page_catalog(client, chrome_page):
    from freehand import server, session
    from test_no_project import record

    sessions = []
    for index in range(65):
        folder = session.create(None, interactive=True)
        record(folder, f"Conversation {index}", index + 1)
        sessions.append(folder.name)
    old = sessions[0]
    page = chrome_page
    page.call("Page.addScriptToEvaluateOnNewDocument", {"source":
        f"localStorage.setItem('freehand.recent-sessions.v1',JSON.stringify([{json.dumps(old)}]));"
        "localStorage.setItem('freehand.recent-sessions.preferences',JSON.stringify({days:0}));"})
    page.navigate(server.address(client.httpd, client.hub))
    page.wait_for("Boolean(view.overview) && Boolean(window.freehandQuickSwitcher)")
    page.wait_for("JSON.parse(localStorage.getItem('freehand.recent-sessions.v1')).length === 12")
    assert page.eval("view.overview.no_project.sessions.length") == 60
    assert page.eval(f"view.overview.no_project.sessions.some(row=>row.id==={json.dumps(old)})") is False
    assert page.eval("JSON.parse(localStorage.getItem('freehand.recent-sessions.v1'))[0]") == old
    keydown(page, "Tab", ctrl=True)
    page.wait_for("Boolean(document.querySelector('.recent-card'))")
    assert page.eval("document.querySelector('.recent-row[aria-selected=true]').dataset.id") == old
