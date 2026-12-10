"""Run the local NTK Wordstream UI on an IPv4 loopback address only."""
from argparse import ArgumentParser
from hmac import compare_digest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from pathlib import Path
from urllib.parse import urlsplit
import webbrowser
from engine import ROOT, MAX_WAV, WordstreamError, executable, model, local_transcribe
from providers import options_for_ui, upload_limit, remote_transcribe

REMOTE_JOB = threading.BoundedSemaphore(1)

class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs":"text/javascript", ".webmanifest":"application/manifest+json"}
    asset_types = {".html",".css",".js",".mjs",".wav",".webmanifest",".svg",".png"}
    def log_message(self,*_): return  # Never log input media URLs, headers, keys or transcripts.
    def end_headers(self):
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Permissions-Policy","microphone=(self), camera=(), geolocation=()")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("Content-Security-Policy","default-src 'self'; connect-src 'self' https:; media-src 'self' blob:; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        return super().end_headers()
    def origin(self, require=False):
        host = self.headers.get("Host")
        port=getattr(self.server,"browser_port",self.server.server_port)
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if host not in allowed:
            self.response(403,{"error":"This server is loopback-only."})
            return False
        origin = self.headers.get("Origin")
        if (origin and origin != "http://"+host) or (require and not origin):
            self.response(403,{"error":"Only this local browser page can call the engine."})
            return False
        return True
    def response(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code);self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(body)));self.end_headers()
        if self.command != "HEAD":
            try: self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError): pass
    def do_GET(self):
        if not self.origin(): return
        path = urlsplit(self.path).path
        if path == "/api/status":
            return self.response(200,{"app":"ntk-wordstream","offlineReady":bool(executable() and model()),"providers":options_for_ui()})
        file = Path(self.translate_path(path)).resolve()
        if path != "/" and (file.parent != (ROOT/"dist").resolve() or file.suffix not in self.asset_types or not file.is_file()):
            return self.response(404,{"error":"Not found."})
        if self.command == "HEAD": super().do_HEAD()
        else: super().do_GET()
    do_HEAD = do_GET
    def do_POST(self):
        if not self.origin(require=True): return
        token=getattr(self.server,"desktop_token",None)
        supplied=self.headers.get("X-Wordstream-Session","")
        if token and (not supplied.isascii() or not compare_digest(supplied,token)):
            return self.response(403,{"error":"Only this desktop session can send requests to its helper."})
        path = urlsplit(self.path).path
        if path not in ("/api/transcribe/local","/api/transcribe/provider"):
            return self.response(404,{"error":"Not found."})
        if self.headers.get("X-Wordstream-Intent") != "transcribe" or self.headers.get("Content-Type") != "audio/wav":
            return self.response(415,{"error":"Expected explicit transcription intent and WAV audio."})
        using_provider = path.endswith("/provider")
        option = self.headers.get("X-Wordstream-Model")
        if using_provider:
            try: limit = upload_limit(option)
            except WordstreamError as exc: return self.response(422,{"error":str(exc)})
            if self.headers.get("X-Wordstream-Consent") != "send-and-bill:" + option:
                return self.response(403,{"error":"Confirm this provider/model and possible charges for each upload."})
        else:
            limit = MAX_WAV
        try: length = int(self.headers.get("Content-Length",""))
        except ValueError: length = -1
        if not 0 < length <= limit:
            return self.response(413,{"error":f"Audio must fit the selected engine’s limit of {limit//1024//1024} MiB."})
        language = self.headers.get("X-Wordstream-Language","auto")
        try:
            self.connection.settimeout(30)
            data = self.rfile.read(length)
            if len(data) != length: raise WordstreamError("Incomplete request.")
            if using_provider:
                if not REMOTE_JOB.acquire(blocking=False):
                    return self.response(409,{"error":"An online job is still running. Wordstream did not send a second request."})
                try: result = remote_transcribe(data,self.headers.get("X-Wordstream-Key"),language,option)
                finally: REMOTE_JOB.release()
            else:
                result = local_transcribe(data,language)
        except WordstreamError as exc:
            return self.response(422,{"error":str(exc)})
        except (ConnectionResetError, TimeoutError):
            return self.response(408,{"error":"Audio upload timed out."})
        return self.response(200,result)

def main():
    options = ArgumentParser(description=__doc__)
    options.add_argument("--port",type=int, default=8081)
    options.add_argument("--open",action="store_true",help="Open the web app after starting.")
    parsed=options.parse_args()
    try:
        with ThreadingHTTPServer(("127.0.0.1",parsed.port),partial(Handler,directory=str(ROOT/"dist"))) as server:
            address=f"http://127.0.0.1:{server.server_port}"
            print(f"NTK Wordstream is ready at {address}. Press Ctrl+C to stop.",flush=True)
            if parsed.open: webbrowser.open(address)
            server.serve_forever()
    except KeyboardInterrupt: pass

if __name__ == "__main__": main()
