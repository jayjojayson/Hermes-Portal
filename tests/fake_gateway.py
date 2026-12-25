"""Drehbuch, das stdio- und WebSocket-Attrappe gemeinsam spielen."""


class Script:
    """Bekommt die Anfragen des Portals und liefert Antworten im Format von Hermes."""

    def __init__(self, ws=False):
        self.ws, self.sid, self.waiting, self.log = ws, "s1", "", []
        self.idle = False

    def event(self, kind, **payload):
        params = {"type": kind, "session_id": self.sid, "payload": payload}
        if self.ws:
            params.update(execution_generation=7, admission_id="adm1")
        return {"jsonrpc": "2.0", "method": "event", "params": params}

    def handle(self, frame):
        method, params, rid = frame.get("method"), frame.get("params") or {}, frame.get("id")
        self.log.append((method, params))
        ok = lambda **r: {"jsonrpc": "2.0", "id": rid, "result": r}   # noqa: E731
        if method in ("session.create", "session.resume"):
            if params.get("session_id") == "weg_123":
                return [{"jsonrpc": "2.0", "id": rid, "error": {"code": 4007, "message": "session not found"}}]
            return [ok(session_id=self.sid, stored_session_id="20260101_000000_live01", info={"model": "standard"})]
        if method == "config.set":
            return [ok(scope="session")]
        if method == "prompt.submit":
            text = params["text"]
            self.idle = "ruht" in text
            out = [ok(status="streaming", admission_id="adm1")]
            other = self.event("message.delta", text="FREMD")
            other["params"]["session_id"] = "andere"
            out += [other, self.event("message.start"), self.event("message.delta", text="Hallo "),
                    self.event("message.delta", text="Welt")]
            if "absturz" in text:
                return out + [None]
            if "gefahr" in text:
                self.waiting = "approval"
                return out + [self.event("tool.start", tool_id="t1", name="terminal", context="rm -rf x"),
                              self.event("approval.request", command="rm -rf x", description="löscht",
                                         prompt_id="p1", choices=["once", "deny"])]
            if "frage" in text:
                self.waiting = "clarify"
                return out + [{"jsonrpc": "2.0", "id": "srv1", "method": "clarify", "params": {
                    "session_id": self.sid, "questions": [{"qid": "q1", "question": "Farbe?", "choices": ["rot"]}]}}]
            if "lang" in text:
                return out
            return out + [self.event("message.complete", text="Hallo Welt", status="complete",
                                     usage={"context_used": 53000, "context_max": 128000})]
        if method == "session.steer":
            if "nein" in params["text"]:
                return [ok(status="rejected")]
            out = [ok(status="queued")]
            if "tool" in params["text"]:
                out += [self.event("tool.start", tool_id="t2", name="terminal", context="ls"),
                        self.event("tool.complete", tool_id="t2", name="terminal", result="x", duration_s=0.1)]
            return out + [self.event("message.complete", text="Mit Hinweis", status="complete")]
        if method in ("approval.respond", "clarify.respond"):
            answer = params.get("choice") or params.get("answer")
            return [ok(), self.event("tool.complete", tool_id="t1", name="terminal", result={"antwort": answer}, duration_s=0.5),
                    self.event("message.delta", text="Fertig: " + answer),
                    self.event("message.complete", text="Fertig: " + answer, status="complete")]
        if rid == "srv1" and "result" in frame:
            return [self.event("message.complete", text="Farbe " + frame["result"]["answers"]["q1"], status="complete")]
        if method == "session.status":
            return [ok(output="Hermes TUI Status\n\nAgent Running: " + ("No" if self.idle else "Yes"))]
        if method == "session.interrupt":
            return [ok(), self.event("message.complete", text="Hallo Welt", status="interrupted")]
        return []
