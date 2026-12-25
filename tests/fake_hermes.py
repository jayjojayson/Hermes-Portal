"""Spielt ``hermes`` für die Tests. Verhalten über die Datei FAKE_STATE steuerbar."""
import json
import os
import sys

state_file = os.environ["FAKE_STATE"]
state = json.load(open(state_file))
args = sys.argv[1:]
with open(os.environ["FAKE_CALLS"], "a") as f:
    f.write("hermes " + json.dumps(args) + "\n")


def fail(text, code=2):
    sys.stderr.write(text + "\n")
    sys.exit(code)


def opt(name, default=None):
    for i, a in enumerate(args):
        if a == name:
            return args[i + 1]
        if a.startswith(name + "="):
            return a[len(name) + 1:]
    return default


def rest():
    return args[args.index("--") + 1:]


def store():
    json.dump(state, open(state_file, "w"))


if args[:2] == ["gateway", "tickets"]:
    if state["mode"] != "ws":
        fail("hermes gateway: error: argument gateway_command: invalid choice: 'tickets'")
    print(json.dumps({"protocol": 1, "purposes": ["interactive"]}))
elif args[:2] == ["gateway", "attach"]:
    if state.get("attach_error"):
        print(json.dumps({"state": "failed", "detail": state["attach_error"], "ticket": "GEHEIM"}))
        sys.exit(1)
    print("Hinweis vor dem JSON")
    print(json.dumps({"state": "ready", "url": state["url"], "protocols": ["hermes-gateway-v1", "ticket.abc"]}))
elif "chat" in args:
    print("Antwort per CLI")
    sys.stderr.write("session_id: 20260101_000000_abcdef\n")
elif args[0] == "sessions" and args[1] in ("pin", "unpin"):
    if not state.get("pins"):
        fail("hermes sessions: error: argument sessions_action: invalid choice: 'pin'")
elif args[0] == "mcp":
    print("  Testing 'x'...\n    Authorization: Bearer eyGEHEIM123\n  " + state.get("mcp_line", "✓ Connected"))
elif args[0] == "kanban":
    if state.get("no_kanban"):
        fail("hermes: error: argument command: invalid choice: 'kanban' (choose from 'chat')")
    tasks = state.setdefault("tasks", {})
    verb = args[3] if args[1] == "--board" else args[1]
    if verb == "boards":
        if "create" in args:
            state.setdefault("boards", ["default"]).append(args[-1])
            store()
        else:
            print(json.dumps([{"slug": b, "name": b, "is_current": b == "default", "db_path": state_file + ".db"}
                              for b in state.get("boards", ["default"])]))
    elif verb == "list":
        print(json.dumps([t for t in tasks.values() if "--archived" in args or t["status"] != "archived"]))
    elif verb == "create":
        t = {"id": "t_%d" % (len(tasks) + 1), "created_at": 1, "title": rest()[0], "body": opt("--body"), "assignee": opt("--assignee"),
             "status": "triage" if "--triage" in args else "ready"}
        tasks[t["id"]] = t
        store()
        print(json.dumps(t))
    elif verb == "show":
        tid = next(a for a in args if a.startswith("t_"))
        if tid not in tasks:
            print("no such task: " + tid)
        else:
            print(json.dumps({"task": tasks[tid], "comments": tasks[tid].get("comments", []), "runs": [], "events": []}))
    elif state.get("refuse"):
        sys.stderr.write("cannot %s t_1\n" % verb)         # alte Versionen: trotzdem Exit-Code 0
    elif verb == "comment":
        tid, text = rest()
        tasks[tid].setdefault("comments", []).append({"author": opt("--author"), "body": text})
        store()
    elif verb == "archive" and "--" not in args:          # mehrere Karten, mit --rm endgültig
        for tid in args[args.index("archive") + 1:]:
            if tid == "--rm":
                continue
            if "--rm" not in args:
                tasks[tid]["status"] = "archived"
            elif tid not in state.get("sticky", []):
                assert tasks[tid]["status"] == "archived", "Hermes löscht nur archivierte Karten"
                del tasks[tid]
        store()
    elif verb == "complete" and state.get("needs_result") and not opt("--result"):
        fail("cannot complete: has no result or summary evidence", 1)
    elif verb in ("complete", "block", "archive"):
        tasks[rest()[0]]["status"] = {"complete": "done", "block": "blocked", "archive": "archived"}[verb]
        store()
    else:
        fail("invalid choice: '%s'" % verb)
else:
    fail("unbekannt")
