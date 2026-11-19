#!/usr/bin/env python3
"""Send one request to a running axibridge-native's control channel and print the reply.

The app must have been started with --control-port N (see native/README.md, "Driving the app
from a script"). The protocol is one JSON object per line over a loopback socket; the first
line authenticates with the token. Points are egui points (the window is 1440 x 900 of them
by default), not the pixels of a screenshot, which on a Retina display has twice as many.

    ctl.py --port N methods
    ctl.py --port N click X Y [--button right] [--count 2] [--shift] [--command] [--hold]
    ctl.py --port N move X Y [--rest SECONDS]
    ctl.py --port N drag X0 Y0 X1 Y1 [--steps 8]
    ctl.py --port N wheel X Y DX DY
    ctl.py --port N key NAME [--command] [--shift] [--alt] [--ctrl] [--hold]
    ctl.py --port N release
    ctl.py --port N type TEXT
    ctl.py --port N screenshot /absolute/out.png [--focus]
    ctl.py --port N inspect
    ctl.py --port N command ID ['{"name": "angels"}']
    ctl.py --port N quit
    ctl.py --port N call ui.click '{"x": 1230, "y": 205}'

The token comes from --token, --token-file, AXIBRIDGE_CONTROL_TOKEN or
AXIBRIDGE_CONTROL_TOKEN_FILE, the same names the app reads. Exit status is 0 when the reply
is ok, 1 when the app answered with an error, 2 when it could not be reached.
"""

import argparse
import json
import os
import socket
import sys

# The app gives a request 60 s before it answers with a timeout itself; wait a little longer.
REPLY_TIMEOUT = 65.0
MODIFIERS = ("shift", "alt", "command", "ctrl")


class Connection:
    """One authenticated connection: a JSON line out, the JSON line with the same id back."""

    def __init__(self, port, token):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=REPLY_TIMEOUT)
        self.lines = self.socket.makefile("r", encoding="utf-8", newline="\n")
        self.next_id = 1
        reply = self.call("auth", {"token": token})
        if not reply.get("ok"):
            raise ConnectionError(reply.get("error", "authentication failed"))

    def call(self, method, params):
        request_id = self.next_id
        self.next_id += 1
        line = json.dumps({"id": request_id, "method": method, "params": params})
        self.socket.sendall(line.encode("utf-8") + b"\n")
        while True:
            answer = self.lines.readline()
            if not answer:
                raise ConnectionError("the app closed the connection")
            reply = json.loads(answer)
            # A null id answers a line the app could not read; any other id is an older request's.
            if reply.get("id") in (None, request_id):
                return reply


def token_of(args):
    """The token, from the flag, the file or the app's own environment variables."""
    # A flag wins over a variable, as in the app.
    token = args.token or (None if args.token_file else os.environ.get("AXIBRIDGE_CONTROL_TOKEN"))
    if token:
        return token
    path = args.token_file or os.environ.get("AXIBRIDGE_CONTROL_TOKEN_FILE")
    if path:
        with open(path, encoding="utf-8") as handle:
            return handle.read().strip()
    sys.exit("ctl.py: no token: give --token, --token-file or AXIBRIDGE_CONTROL_TOKEN(_FILE)")


def held(args):
    """The modifier flags that were given, as the protocol's top-level booleans."""
    return {name: True for name in MODIFIERS if getattr(args, name, False)}


def requests_of(args):
    """The (method, params) pairs one command line stands for; only `drag` is more than one."""
    # Not `command`: that name is the Command modifier flag.
    command = "fire" if args.action == "command" else args.action
    if command == "methods":
        return [("methods", {})]
    if command == "quit":
        return [("app.quit", {})]
    if command == "inspect":
        return [("ui.inspect", {})]
    if command == "fire":
        params = {"id": args.id}
        if args.params is not None:
            params["params"] = json.loads(args.params)
        return [("app.command", params)]
    if command == "call":
        return [(args.method, json.loads(args.params))]
    if command == "click":
        params = {"x": args.x, "y": args.y, "button": args.button, "count": args.count, **held(args)}
        if args.hold:
            params["hold"] = True
        return [("ui.click", params)]
    if command == "move":
        return [("ui.move", {"x": args.x, "y": args.y, "rest": args.rest, **held(args)})]
    if command == "drag":
        # Press at the start and keep it down, move in steps, let go at the end.
        steps = max(args.steps, 1)
        along = [(args.x0 + (args.x1 - args.x0) * i / steps, args.y0 + (args.y1 - args.y0) * i / steps) for i in range(1, steps + 1)]
        press = ("ui.click", {"x": args.x0, "y": args.y0, "button": args.button, "hold": True, **held(args)})
        moves = [("ui.move", {"x": x, "y": y, **held(args)}) for x, y in along]
        return [press, *moves, ("ui.release", {"x": args.x1, "y": args.y1})]
    if command == "wheel":
        return [("ui.wheel", {"x": args.x, "y": args.y, "dx": args.dx, "dy": args.dy, **held(args)})]
    if command == "key":
        params = {"key": args.key, **held(args)}
        if args.hold:
            params["hold"] = True
        return [("ui.key", params)]
    if command == "release":
        return [("ui.release", {})]
    if command == "type":
        return [("ui.type", {"text": args.text})]
    if command == "screenshot":
        params = {"path": os.path.abspath(args.path)}
        if args.focus:
            params["focus"] = True
        return [("ui.screenshot", params)]
    raise AssertionError(command)


def parser():
    top = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    top.add_argument("--port", type=int, required=True, help="the app's --control-port")
    top.add_argument("--token", help="the control token (64 hex characters)")
    top.add_argument("--token-file", help="a file holding the token (the app's --control-token-file)")
    commands = top.add_subparsers(dest="action", required=True)

    def modifiers(sub):
        for name in MODIFIERS:
            sub.add_argument(f"--{name}", action="store_true", help=f"hold {name}")

    def point(sub, *names):
        for name in names:
            sub.add_argument(name, type=float, help="egui points")

    commands.add_parser("methods", help="list the methods the app serves")
    commands.add_parser("quit", help="ask the window to close, as its close button does")
    commands.add_parser("inspect", help="the texts the last pass painted, with rects, and the app's state")
    # Parsed under another name: `command` is the Command modifier flag's attribute.
    fire = commands.add_parser("command", help="fire a command by id, as the native menu does (edit.undo, axibridge.open, ...)")
    fire.add_argument("id")
    fire.add_argument("params", nargs="?", help="the command's parameters as JSON")
    call = commands.add_parser("call", help="send any method with raw JSON params")
    call.add_argument("method")
    call.add_argument("params", nargs="?", default="{}")
    click = commands.add_parser("click", help="move there and click")
    point(click, "x", "y")
    click.add_argument("--button", default="left", choices=("left", "right", "middle"))
    click.add_argument("--count", type=int, default=1, help="2 is a double click")
    click.add_argument("--hold", action="store_true", help="leave the button down until `release`")
    modifiers(click)
    move = commands.add_parser("move", help="move the pointer (drags while a button is held)")
    point(move, "x", "y")
    move.add_argument("--rest", type=float, default=0.0, help="seconds to rest there, for hover")
    modifiers(move)
    drag = commands.add_parser("drag", help="press, move in steps, release")
    point(drag, "x0", "y0", "x1", "y1")
    drag.add_argument("--button", default="left", choices=("left", "right", "middle"))
    drag.add_argument("--steps", type=int, default=8)
    modifiers(drag)
    wheel = commands.add_parser("wheel", help="scroll by (dx, dy) points with the pointer there")
    point(wheel, "x", "y", "dx", "dy")
    modifiers(wheel)
    key = commands.add_parser("key", help="press a key by name (Enter, Escape, A, F5, ...)")
    key.add_argument("key")
    key.add_argument("--hold", action="store_true", help="leave the key down until `release`")
    modifiers(key)
    commands.add_parser("release", help="let go of everything held")
    text = commands.add_parser("type", help="type text into the focused field")
    text.add_argument("text")
    shot = commands.add_parser("screenshot", help="save the window as a PNG")
    shot.add_argument("path")
    shot.add_argument("--focus", action="store_true", help="bring the window forward first (a fully covered window is not drawn)")
    return top


def main():
    args = parser().parse_args()
    try:
        connection = Connection(args.port, token_of(args))
    except OSError as error:
        print(f"ctl.py: cannot reach the app on port {args.port}: {error}", file=sys.stderr)
        return 2
    ok = True
    for method, params in requests_of(args):
        reply = connection.call(method, params)
        print(json.dumps(reply))
        ok = ok and bool(reply.get("ok"))
        if not ok:
            break
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
