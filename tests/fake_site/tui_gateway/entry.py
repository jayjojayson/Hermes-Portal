"""stdio-Gateway-Attrappe: eine JSON-Zeile rein, beliebig viele raus."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fake_gateway import Script  # noqa: E402

with open(os.environ["FAKE_CALLS"], "a") as f:
    f.write("stdio model=%s yolo=%s home=%s\n" % (
        os.environ.get("HERMES_MODEL"), os.environ.get("HERMES_YOLO_MODE"), os.environ.get("HERMES_HOME")))
script = Script()


def send(frame):
    sys.stdout.write(json.dumps(frame) + "\n")
    sys.stdout.flush()


sys.stdout.write("keine JSON-Zeile\n")
send(script.event("gateway.ready"))
for line in sys.stdin:
    for out in script.handle(json.loads(line)):
        if out is None:
            sys.stderr.write("abgestürzt\n")
            sys.exit(1)
        send(out)
