"""Check the frozen helper from its installed location. Sends only local traffic."""
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError

payload=Path(sys.argv[1]).resolve()
audio=Path("dist/sample.wav").read_bytes()
env={**os.environ,"WORDSTREAM_WHISPER":str(payload/"engine/whisper-cli.exe"),
     "WORDSTREAM_MODEL":str(payload/"engine/ggml-base-q5_1.bin")}
proc=subprocess.Popen([str(payload/"wordstream-backend.exe")],env=env,stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
try:
    q=queue.Queue()
    threading.Thread(target=lambda:q.put(proc.stdout.readline().decode()),daemon=True).start()
    line=q.get(timeout=45).strip()
    match=re.fullmatch(r"WORDSTREAM_READY (\d+) ([a-f0-9]{64})",line)
    if not match: raise RuntimeError("Packaged helper did not report session readiness.")
    port,token=match.groups()
    assert port.isdecimal() and 1024<=int(port)<=65535
    origin=f"http://127.0.0.1:{port}"
    headers={"Origin":origin,"X-Wordstream-Intent":"transcribe","Content-Type":"audio/wav"}
    with urlopen(origin+"/api/status",timeout=10) as response:
        assert json.load(response)["offlineReady"],"Offline engine was not bundled correctly."
    try:
        urlopen(Request(origin+"/api/transcribe/local",data=audio,headers=headers),timeout=10)
        raise AssertionError("Desktop helper accepted a request without the session proof.")
    except HTTPError as error:
        assert error.code==403
    with urlopen(Request(origin+"/api/transcribe/local",data=audio,
                 headers={**headers,"X-Wordstream-Session":token}),timeout=120) as response:
        result=json.load(response)
    assert "short sample recording" in result["text"].lower(),result
    assert result["chunks"],result
    proc.stdin.close()
    assert proc.wait(timeout=10)==0,"Helper did not exit cleanly on parent channel closure."
    print("Installed Windows helper: session restriction, local offline transcription, timestamps and shutdown passed.")
finally:
    if proc.poll() is None:
        proc.kill();proc.wait()
