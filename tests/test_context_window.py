"""Context window: from the model list (cached) or the built-in table, in the status line and bar; overflow."""
from __future__ import annotations

import io
import json
from http.server import BaseHTTPRequestHandler

import pytest
from rich.console import Console

from fake_providers import _Server
from fakes import FakeAuth, FakeResponses, call, developer_texts, say, load_runtime, make_session, send_json, transcript
from freehand import session, ui
from test_runtime import serve


def test_the_model_sees_the_window_in_its_status_line(tmp_path):
    srv = FakeResponses([[call("bash", 1, command="true")], [say("ok")]])
    try:
        h = make_session(tmp_path, srv.url, context_window=500000)
        assert load_runtime(h).Agent(h).run() == 0
    finally:
        srv.close()
    status = [t for t in developer_texts(transcript(h)) if "[harness] turn 1" in t][0]
    assert "context 1,000 / 500,000 tokens" in status


def test_benchmark_sessions_without_a_window_keep_the_old_status_line(tmp_path):
    srv = FakeResponses([[call("bash", 1, command="true")], [say("ok")]])
    try:
        h = make_session(tmp_path, srv.url)
        assert load_runtime(h).Agent(h).run() == 0
    finally:
        srv.close()
    status = [t for t in developer_texts(transcript(h)) if "[harness] turn 1" in t][0]
    assert "context 1,000 tokens |" in status


def test_new_sessions_take_the_window_from_the_cache_then_the_table(tmp_path, monkeypatch):
    d = session.create(tmp_path, interactive=True, overrides={"model": "gpt-6-astra"})
    assert json.loads((d / "config.json").read_text())["context_window"] == 272000
    fake = FakeAuth()
    try:
        session.refresh_models("t", fake.url + "/v1")           # the fake lists gpt-6.1-sol without a window
    finally:
        fake.close()
    cache = json.loads((session.auth.home() / "models.json").read_text())
    assert "gpt-6.1-sol" in cache["models"] and cache["fetched"] > 0
    cache["models"]["gpt-6.1-sol"]["context_window"] = 123456
    (session.auth.home() / "models.json").write_text(json.dumps(cache))
    d2 = session.create(tmp_path, interactive=True, overrides={"model": "gpt-6.1-sol"})
    assert json.loads((d2 / "config.json").read_text())["context_window"] == 123456
    assert session.context_window("unknown-model") is None


def test_an_overflow_ends_the_turn_as_context_full(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            send_json(self, 400, {"error": {"code": "context_length_exceeded", "type": "invalid_request_error",
                                            "message": "Your input exceeds the context window of this model."}})

    server, url = serve(Handler)
    try:
        h = make_session(tmp_path, url, context_window=272000)
        agent = load_runtime(h).Agent(h)
        agent.start()
        status, summary = agent.submit("hello")
    finally:
        server.shutdown()
        server.server_close()
    assert status == "context_full" and "272,000" in summary


FM_OVERFLOW = {"error": {"message": "The session's transcript exceeded the model's context size.",
                         "type": "server_error", "code": "500"}}


@pytest.mark.parametrize("stream", [True, False])
def test_apple_fm_overflow_is_context_full_and_not_retried(tmp_path, stream):
    # `fm serve` reports overflow as a server error: in-stream after HTTP 200, or HTTP 500 without streaming.
    # Each retry would resend the whole conversation against Apple's daily PCC quota.
    posts = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            posts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            if not stream:
                return send_json(self, 500, FM_OVERFLOW)
            data = (b'data: {"choices":[{"index":0,"delta":{"role":"assistant"}}]}\n\n'
                    b"event: error\ndata: " + json.dumps(FM_OVERFLOW).encode() + b"\n\n")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server, url = serve(Handler)
    try:
        h = make_session(tmp_path, url, provider="openai-chat", model="pcc", auth="none", stream=stream,
                         context_window=32768)
        agent = load_runtime(h).Agent(h)
        agent.start()
        status, summary = agent.submit("hello")
    finally:
        server.shutdown()
        server.server_close()
    assert status == "context_full" and "32,768" in summary
    assert len(posts) == 1


@pytest.mark.parametrize("overflow, used, status, attempts", [
    ("length", 8192, "context_full", 1),
    ("rejected", 8192, "context_full", 1),
    ("length", 8191, "error", 3),
    ("empty", 8191, "error", 3),
])
def test_large_terminal_paste_can_run_tools_then_rewind_an_overflow(tmp_path, monkeypatch, overflow, used, status,
                                                                  attempts):
    log = "PR build: completed sample job successfully\n" * 500
    first, second = "First log:\n" + log, "Second log:\n" + log

    def respond(handler, k, body):
        pasted = any(second in (m.get("content") or "") for m in body["messages"])
        if pasted and overflow == "rejected":
            return send_json(handler, 400, {"error": {"code": "context_length_exceeded"}})
        msg = {"role": "assistant", "content": None if pasted else "Ready"}
        finish = "length" if pasted and overflow == "length" else "stop"
        if k == 0:
            finish = "tool_calls"
            msg["tool_calls"] = [{"id": "write", "type": "function", "function": {
                "name": "bash", "arguments": json.dumps({"command": "echo done > result.txt"})}}]
        usage = {"prompt_tokens": used if pasted else 7600, "completion_tokens": 0 if pasted else 5}
        send_json(handler, 200, {"choices": [{"message": msg, "finish_reason": finish}], "usage": usage})

    def conversation_only(title, rows, **kwargs):
        if title == "Rewind":
            return kwargs["initial"]
        return [label for label, _ in rows].index("Restore conversation")

    srv = _Server(respond)
    work = tmp_path / "work"
    work.mkdir()
    try:
        cfg = {"api_base": srv.url, "provider": "openai-chat", "model": "fake", "auth": "none",
               "context_window": 8192, "max_turns": 3}
        d = session.create(work, interactive=True, overrides=cfg)
        buf = io.StringIO()
        app = ui.Interactive(d, work, console=Console(file=buf, width=120))

        def turn(text):
            app.handle(text)
            app.worker.join(30)
            assert not app.busy

        turn(app.on_paste(first) + "check")
        assert srv.requests[0]["messages"][-1]["content"].endswith(first + " check")
        assert (work / "result.txt").read_text().strip() == "done"
        assert app.context_level() == 7600 / 8192
        turn(app.on_paste(second) + "check")
        # Both logs fit in the default 20k-token retained tail. Even forced compaction has no prefix to summarize.
        assert len(srv.requests) == 2 + attempts and all(r.get("tools") for r in srv.requests)
        assert app.agent.meta["status"] == status
        message = " ".join(buf.getvalue().split())
        assert "/rewind" in message and "Restore conversation" in message and "keep your files" in message
        assert ("shorten" in message.lower()) == (overflow != "empty")
        assert "/rewind" not in app.agent.meta["finish_summary"]
        if status == "context_full":
            assert "Context full" in message and "8,192" in message
        else:
            assert ("token limit" if overflow == "length" else "no final answer") in message
            assert "nearly full" in message
            assert "100% full" not in message and "Context full" not in message
        assert list(ui.export.timeline(d))[-1]["status"] == status

        (work / "result.txt").write_text("keep this edit")
        monkeypatch.setattr(app, "select", conversation_only)
        app.handle("/rewind")
        assert app.prefill == second + " check"
        assert app.context_level() < 1
        assert app.agent.meta["status"] == "idle"
        turn("shorter request")
        assert app.agent.meta["status"] == "idle" and len(srv.requests) == 3 + attempts
        assert app.context_level() == 7600 / 8192
        assert all(e["kind"] != "turn_end" for e in ui.export.timeline(d))
        assert srv.requests[-1]["messages"][-1]["content"] == "shorter request"
        assert "Second log:" not in str(srv.requests[-1]) and "First log:" in str(srv.requests[-1])
        assert (work / "result.txt").read_text() == "keep this edit"
    finally:
        srv.close()


@pytest.mark.parametrize("usage", [{}, {"usage": {"output_tokens": 1}}])
def test_missing_input_usage_after_rewind_does_not_reuse_a_full_window(tmp_path, monkeypatch, usage):
    d = session.create(tmp_path, interactive=True, overrides={"context_window": 8192})
    app = ui.Interactive(d, tmp_path, console=Console(file=io.StringIO()))
    agent = app.agent
    empty = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "output": []}
    replies = iter([{**empty, "usage": {"input_tokens": 8192}}, {**empty, **usage},
                    {"status": "completed", "output": [say("done")], "usage": {"input_tokens": 100}}])
    sent = []

    def respond():
        sent.append(list(agent.items))
        return next(replies)

    agent.call_model = respond
    assert agent.submit("sample log\n" * 2000)[0] == "context_full"
    monkeypatch.setattr(app, "select", lambda *args, **kwargs: 0)  # only message, Restore conversation
    app.handle("/rewind")
    assert not agent.items and app.context_level() == 0
    assert agent.submit("short") == ("replied", "done")
    assert len(sent) == 3 and sent[1] == sent[2] == [agent.provider.user([{"type": "input_text", "text": "short"}])]
    assert app.context_level() == 100 / 8192


@pytest.mark.parametrize("window, used", [(None, 8192), (8192, 8191), (8192, 8192), (8192, 8193)])
def test_an_empty_length_stop_uses_measured_input_not_the_rounded_meter(tmp_path, window, used):
    h = make_session(tmp_path, "http://127.0.0.1:1", context_window=window, max_turns=2)
    agent = load_runtime(h).Agent(h)
    agent.start()
    replies = iter([{"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"},
                     "output": [], "usage": {"input_tokens": used, "output_tokens": 0}},
                    {"status": "completed", "output": [say("continued")]}])
    agent.call_model = lambda: next(replies)
    status, answer = agent.submit("sample log\n" * 3200)
    if window and used >= window:
        assert status == "context_full" and agent.meta["model_calls"] == 1
        assert len(transcript(h)) == 1
    else:
        assert (status, answer) == ("replied", "continued")


@pytest.mark.parametrize("usage, output", [
    (None, []),
    ({"input_tokens": 8191}, []),
    ({"input_tokens": 8191, "output_tokens": 0}, []),
    ({"input_tokens": 8191, "output_tokens": 1}, []),
    ({"input_tokens": 8191, "output_tokens": 1}, [say(" \n")]),
])
def test_empty_length_stops_cannot_loop_regardless_of_usage(tmp_path, usage, output):
    h = make_session(tmp_path, "http://127.0.0.1:1", context_window=8192, max_turns=5)
    agent = load_runtime(h).Agent(h)
    agent.start()
    response = {"status": "incomplete", "incomplete_details": {"reason": "length"}, "output": output}
    if usage is not None:
        response["usage"] = usage
    agent.call_model = lambda: response
    status, message = agent.submit("sample log\n" * 2000)
    assert status == "error" and "token limit" in message and "/rewind" not in message
    assert agent.meta["model_calls"] == 3 and len(transcript(h)) == 1 and not agent.notes


def test_chat_empty_length_stops_retry_the_same_input_and_keep_usage(tmp_path):
    def respond(handler, k, body):
        choice = {"message": {"role": "assistant", "content": None}, "finish_reason": "length"}
        send_json(handler, 200, {"choices": [choice], "usage": {"prompt_tokens": 8191, "completion_tokens": 1}})

    srv = _Server(respond)
    try:
        h = make_session(tmp_path, srv.url, provider="openai-chat", auth="none", context_window=8192, max_turns=5)
        agent = load_runtime(h).Agent(h)
        agent.start()
        status, message = agent.submit("sample log\n" * 2000)
    finally:
        srv.close()
    assert status == "error" and "token limit" in message and "/rewind" not in message
    assert len(srv.requests) == 3 and agent.meta["output_tokens"] == 3
    assert all(r["messages"] == srv.requests[0]["messages"] for r in srv.requests)


def test_length_stop_with_partial_output_and_no_usage_still_continues(tmp_path):
    h = make_session(tmp_path, "http://127.0.0.1:1", context_window=8192, max_turns=2)
    agent = load_runtime(h).Agent(h)
    agent.start()
    replies = iter([{"status": "incomplete", "incomplete_details": {"reason": "length"}, "output": [say("start")]},
                    {"status": "completed", "output": [say("continued")]}])
    agent.call_model = lambda: next(replies)
    assert agent.submit("go") == ("replied", "continued")
    assert [item["content"][0]["text"] for item in transcript(h) if item.get("role") == "assistant"] == [
        "start", "continued"]


def test_status_bar_shows_used_over_window(tmp_path):
    h = make_session(tmp_path, "http://127.0.0.1:1", context_window=500000, model="gpt-6.1-sol")
    agent = load_runtime(h).Agent(h)
    agent.start()
    agent.meta["last_context_tokens"] = 450000
    assert "context 450.0K/500.0K (90%)" in ui.status_text(agent)


def test_every_current_claude_model_through_a_gateway_has_its_window():
    # a model without a window has no context meter, and the model is never told how full its context is
    for name in ("claude-sonnet-4-6", "claude-opus-4-7", "claude-opus-4-6", "claude-opus-4-8", "claude-haiku-5-5"):
        assert session.context_window(f"gw-anthropic-{name}") == 1000000, name
    assert session.context_window("gw-anthropic-claude-haiku-4-5") == 200000


def test_every_claude_or_gpt_model_with_a_window_has_a_price():
    # The two tables are kept by hand; a model in one and not the other showed no cost (sonnet-4-6 did)
    from freehand.runtime import agent
    missing = [m for m in session.CONTEXT_WINDOWS if m.startswith(("claude-", "gpt-")) and m not in agent.PRICING]
    assert not missing, missing


@pytest.mark.parametrize("reason, expected", [
    ("context_window_exceeded", "context_full"),
    ("context_length_exceeded", "context_full"),
    ("model_context_window_exceeded", "context_full"),
    ("content_filter", "stopped_refusal"),
])
def test_gateway_stop_retains_mid_turn_user_input(tmp_path, reason, expected):
    h = make_session(tmp_path, "http://127.0.0.1:1", max_turns=2)
    agent = load_runtime(h).Agent(h)
    agent.start()
    follow = agent.provider.user([{"type": "input_text", "text": "also this"}])
    agent.call_model = lambda: {"status": "incomplete", "incomplete_details": {"reason": reason},
                                "output": [follow, say("unfinished")], "_steered": ["also this"]}
    assert agent.submit("first")[0] == expected
    assert agent.meta["model_calls"] == 1
    assert transcript(h) == [agent.provider.user([{"type": "input_text", "text": "first"}]), follow]
