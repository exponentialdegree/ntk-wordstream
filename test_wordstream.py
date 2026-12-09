from pathlib import Path
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import partial
from unittest.mock import patch

import engine
import providers
import server
from setup_offline import copy_and_check
from wordstream_mcp import input_wav

SAMPLE = (engine.ROOT/"dist"/"sample.wav").read_bytes()
FIXTURE = {"text":"Example.","chunks":[{"timestamp":[0,1],"text":"Example."}]}

class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ip="127.0.0.1"
        cls.httpd=server.ThreadingHTTPServer((cls.ip,0),partial(server.Handler,directory=str(engine.ROOT/"dist")))
        cls.runner=threading.Thread(target=cls.httpd.serve_forever,daemon=True);cls.runner.start()
    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown();cls.httpd.server_close();cls.runner.join()
    def call(self,path,method="GET",body=None,headers=None):
        c=http.client.HTTPConnection(self.ip,self.httpd.server_port,timeout=5)
        try:
            c.request(method,path,body=body,headers=headers or {})
            r=c.getresponse()
            return r.status,dict(r.getheaders()),r.read()
        finally:c.close()
    def test_home_and_runtime_status(self):
        response,headers,data=self.call("/")
        self.assertEqual(response,200)
        self.assertIn(b"NTK Wordstream",data)
        self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
        response,headers,data=self.call("/api/status")
        self.assertEqual(response,200)
        self.assertEqual(json.loads(data)["app"],"ntk-wordstream")
        self.assertEqual(self.call("/../../engine.py")[0],404)
        self.assertEqual(self.call("/",headers={"Host":"unsafe.example"})[0],403)
        self.assertEqual(self.call("/core.mjs")[1]["Content-type"],"text/javascript")
    def test_offline_route_uses_local_engine_only(self):
        origin=f"http://{self.ip}:{self.httpd.server_port}"
        headers={"Origin":origin,"Content-Type":"audio/wav","X-Wordstream-Intent":"transcribe"}
        with patch("server.local_transcribe",return_value=FIXTURE) as run, patch("server.remote_transcribe") as remote:
            self.assertEqual(self.call("/api/transcribe/local","POST",SAMPLE,{**headers,"Origin":"https://other.example"})[0],403)
            self.assertEqual(self.call("/api/transcribe/local","POST",SAMPLE,{k:v for k,v in headers.items() if k!="Origin"})[0],403)
            self.assertEqual(self.call("/api/transcribe/local","POST",SAMPLE,{**headers,"X-Wordstream-Intent":"unknown"})[0],415)
            code,_,data=self.call("/api/transcribe/local","POST",SAMPLE,headers)
            self.assertEqual(code,200);self.assertEqual(json.loads(data),FIXTURE)
            run.assert_called_once_with(SAMPLE,"auto");remote.assert_not_called()
    def test_provider_route_requires_explicit_consent(self):
        origin=f"http://{self.ip}:{self.httpd.server_port}"
        headers={"Origin":origin,"Content-Type":"audio/wav","X-Wordstream-Intent":"transcribe","X-Wordstream-Key":"a-test-only-key-not-real","X-Wordstream-Model":"openai-whisper"}
        with patch("server.remote_transcribe",return_value=FIXTURE) as run:
            self.assertEqual(self.call("/api/transcribe/provider","POST",SAMPLE,headers)[0],403)
            self.assertEqual(self.call("/api/transcribe/provider","POST",SAMPLE,{**headers,"X-Wordstream-Model":"https://example.org","X-Wordstream-Consent":"send-and-bill:https://example.org"})[0],422)
            self.assertEqual(self.call("/api/transcribe/provider","POST",SAMPLE,{**headers,"X-Wordstream-Consent":"send-and-bill:groq-turbo"})[0],403)
            run.assert_not_called()
            code,_,data=self.call("/api/transcribe/provider","POST",SAMPLE,{**headers,"X-Wordstream-Consent":"send-and-bill:openai-whisper"})
            self.assertEqual(code,200);self.assertEqual(json.loads(data),FIXTURE)
            run.assert_called_once_with(SAMPLE,headers["X-Wordstream-Key"],"auto","openai-whisper")
class Engines(unittest.TestCase):
    def test_wav_duration_and_truncation(self):
        self.assertGreater(engine.pcm_duration(SAMPLE),3)
        with self.assertRaises(engine.WordstreamError): engine.pcm_duration(SAMPLE[:-5])
    def test_native_adapter_returns_timestamped_text(self):
        with tempfile.TemporaryDirectory() as path:
            fake=Path(path)/"mock_whisper"
            if os.name=="nt": self.skipTest("POSIX process fixture")
            fake.write_text("#!"+sys.executable+"\n"+"import json,pathlib,sys\np=pathlib.Path(sys.argv[sys.argv.index('-of')+1]+'.json')\np.write_text(json.dumps({'transcription':[{'text':' Example. ','offsets':{'from':0,'to':1000}}]}))\n")
            fake.chmod(0o755)
            with patch("engine.executable",return_value=fake),patch("engine.model",return_value=Path(path)/"fixture-model"):
                self.assertEqual(engine.local_transcribe(SAMPLE),FIXTURE)
    def test_provider_payload_never_calls_live(self):
        result=type("R",(),{"status":200,"read":lambda self,length: b'{"text":"Example.","segments":[{"text":"Example.","start":0,"end":1}]}'})()
        with patch("providers.http.client.HTTPSConnection") as factory:
            conn=factory.return_value;conn.getresponse.return_value=result
            self.assertEqual(providers.remote_transcribe(SAMPLE,"a-test-only-key-not-real","auto","openai-whisper"),{**FIXTURE,"timing":"provider"})
            factory.assert_called_once();self.assertEqual(factory.call_args.args,("api.openai.com",))
            method,path,data,headers=conn.request.call_args.args
            self.assertEqual((method,path),("POST","/v1/audio/transcriptions"))
            self.assertIn(b"verbose_json",data);self.assertIn(SAMPLE,data)
            self.assertEqual(headers["Authorization"],"Bearer a-test-only-key-not-real")
    def test_installer_refuses_bad_hash(self):
        with tempfile.TemporaryDirectory() as path:
            src,dest=Path(path)/"source",Path(path)/"target"
            src.write_bytes(b"fixture")
            with self.assertRaises(RuntimeError):copy_and_check(dest,"","invalid",1024,src)
    def test_input_rejects_files_outside_folder(self):
        with tempfile.TemporaryDirectory() as path:
            root=Path(path).resolve()
            p=root/"allowed.wav";p.write_bytes(SAMPLE)
            self.assertEqual(input_wav(root,"allowed.wav"),SAMPLE)
            for x in ("../other.wav",str(p),"missing.wav","../../file.wav"):
                with self.assertRaises(engine.WordstreamError):input_wav(root,x)
            outside=root.parent/"outside-ntk-tmp.wav"
            if os.name!="nt":
                (root/"link.wav").symlink_to(outside)
                with self.assertRaises(engine.WordstreamError):input_wav(root,"link.wav")
    def test_stdio_mcp_real_entry_point(self):
        def rpc(method,params=None,id=None):
            return {"jsonrpc":"2.0","method":method,**({"id":id} if id else {}),**({"params":params} if params else {})}
        requests=[rpc("initialize",{"protocolVersion":"2025-11-25"},1),rpc("notifications/initialized"),
                  rpc("tools/list",id=2),rpc("tools/call",{"name":"wordstream_format_subtitles","arguments":{"format":"vtt","cues":[{"start":.5,"end":1,"text":"A & B"}]}},3),
                  rpc("tools/call",{"name":"wordstream_transcribe_wav","arguments":{"file":"nothing.wav"}},4)]
        output=subprocess.run([sys.executable,str(engine.ROOT/"wordstream_mcp.py")],
            input="".join(json.dumps(x)+"\n" for x in requests),capture_output=True,text=True,timeout=10,check=True)
        replies=[json.loads(line) for line in output.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies],[1,2,3,4])
        self.assertNotIn("wordstream_transcribe_wav",[t["name"] for t in replies[1]["result"]["tools"]])
        self.assertIn("00:00:00.500 --> 00:00:01.000",replies[2]["result"]["content"][0]["text"])
        self.assertIn("A &amp; B",replies[2]["result"]["content"][0]["text"])
        self.assertTrue(replies[3]["result"]["isError"])

if __name__=="__main__": unittest.main()
