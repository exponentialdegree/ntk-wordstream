"""Private Tauri sidecar entry point. Keep the parent's stdin pipe open while serving."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import secrets
import sys
import threading

from engine import ROOT, executable, model, stop_local_jobs
from server import Handler

DESKTOP_PORT = 17841

def main():
    # The loopback address is fixed; only the port can fall back on local contention.
    # Prefer a stable origin so safe browser workspace preferences survive restarts.
    handler = partial(Handler,directory=str(ROOT/"dist"))
    try:
        server = ThreadingHTTPServer(("127.0.0.1",DESKTOP_PORT),handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1",0),handler)
    server.desktop_token=secrets.token_hex(32)
    def stop_when_parent_exits():
        try: sys.stdin.buffer.read(1)
        finally:
            stop_local_jobs()
            server.shutdown()
    with server:
        threading.Thread(target=stop_when_parent_exits,daemon=True).start()
        if not executable() or not model():
            print("WORDSTREAM_HAS_NO_OFFLINE_ENGINE",flush=True)
        print(f"WORDSTREAM_READY {server.server_port} {server.desktop_token}",flush=True)
        try: server.serve_forever(poll_interval=.12)
        finally: stop_local_jobs()

if __name__=="__main__": main()
