"""Keep one booted emulator around and run snippets in it.

    python3 -m harness.daemon serve &      # boots, opens the Calculator
    python3 -m harness.daemon run 'print(p.display)'
    python3 -m harness.daemon stop
Snippets see: emu, shot, CalcProbe, probe() (cached CalcProbe).
"""
import contextlib
import io
import os
import socket
import sys
import traceback
from pathlib import Path

SOCK = str(Path(os.environ.get("TMPDIR", "/tmp")) / "calc-daemon.sock")


def serve():
    from .session import open_calculator, shot
    from .calc import CalcProbe
    emu = open_calculator()
    env = {"emu": emu, "shot": lambda n: shot(emu, n), "CalcProbe": CalcProbe}
    cache = {}

    def probe():
        if "p" not in cache:
            cache["p"] = CalcProbe(emu)
        return cache["p"]
    env["probe"] = probe
    if os.path.exists(SOCK):
        os.unlink(SOCK)
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(SOCK)
    srv.listen(1)
    print("ready", flush=True)
    try:
        while True:
            conn, _ = srv.accept()
            code = b""
            while not code.endswith(b"\0"):
                chunk = conn.recv(65536)
                if not chunk:
                    break
                code += chunk
            code = code.rstrip(b"\0").decode()
            if code == "__stop__":
                conn.sendall(b"bye")
                conn.close()
                break
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    exec(code, env)
                except Exception:
                    traceback.print_exc()
            conn.sendall(out.getvalue().encode())
            conn.close()
    finally:
        emu.close()
        os.unlink(SOCK)


def send(code):
    s = socket.socket(socket.AF_UNIX)
    s.connect(SOCK)
    s.sendall(code.encode() + b"\0")
    data = b""
    while True:
        chunk = s.recv(65536)
        if not chunk:
            break
        data += chunk
    return data.decode()


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "serve":
        serve()
    elif cmd == "run":
        print(send(sys.argv[2]), end="")
    elif cmd == "stop":
        print(send("__stop__"))
