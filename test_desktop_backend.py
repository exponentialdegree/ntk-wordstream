"""Exercise the desktop helper's real CLI without a package or any network services."""
import http.client
import json
import os
import queue
import re
import subprocess
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIO = (HERE/"dist"/"sample.wav").read_bytes()

class SidecarTest(unittest.TestCase):
    def test_cli_advertises_bound_address_rejects_wrong_token_and_stops_on_eof(self):
        proc=subprocess.Popen([sys.executable,str(HERE/"desktop_backend.py")],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            stream=queue.Queue()
            def capture():
                for _ in range(2): stream.put(proc.stdout.readline().decode().strip())
            threading.Thread(target=capture,daemon=True).start()
            line=stream.get(timeout=10)
            if line=="WORDSTREAM_HAS_NO_OFFLINE_ENGINE": line=stream.get(timeout=10)
            match=re.fullmatch(r"WORDSTREAM_READY (\d+) ([a-f0-9]{64})",line)
            self.assertIsNotNone(match)
            port,token=match.groups()
            origin=f"http://127.0.0.1:{port}"
            h={"Origin":origin,"X-Wordstream-Intent":"transcribe","Content-Type":"audio/wav"}
            def call(method,path,body=None,headers=None):
                conn=http.client.HTTPConnection("127.0.0.1",int(port),timeout=30)
                try:
                    conn.request(method,path,body=body,headers=headers or {})
                    resp=conn.getresponse();return resp.status,json.loads(resp.read())
                finally:conn.close()
            code,status=call("GET","/api/status")
            self.assertEqual(code,200)
            self.assertEqual(status["app"],"ntk-wordstream")
            for bad in ({},{ "X-Wordstream-Session": "wrong-token" }):
                self.assertEqual(call("POST","/api/transcribe/local",AUDIO,{**h,**bad})[0],403)
            self.assertEqual(call("POST","/api/transcribe/local",AUDIO,{**h,"Origin":"https://outside.example","X-Wordstream-Session":token})[0],403)
            code,result=call("POST","/api/transcribe/local",AUDIO,{**h,"X-Wordstream-Session":token})
            if status["offlineReady"]:
                self.assertEqual(code,200)
                self.assertIn("short sample recording",result["text"].lower())
                self.assertTrue(result["chunks"])
            else:
                self.assertEqual(code,422)
                self.assertIn("offline engine is not set up",result["error"])
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=8),0)
            with self.assertRaises(OSError): call("GET","/api/status")
        finally:
            if proc.poll() is None: proc.kill();proc.wait()
            for stream in (proc.stdin,proc.stdout,proc.stderr):
                if stream and not stream.closed: stream.close()
