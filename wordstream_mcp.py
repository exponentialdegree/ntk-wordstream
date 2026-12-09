"""Local stdio-only MCP bridge. No network, credentials, arbitrary commands or writes."""
import argparse
import json
import math
from pathlib import Path
import sys
from engine import MAX_WAV, WordstreamError, executable, model, local_transcribe

VERSIONS = {"2024-11-05","2025-03-26","2025-06-18","2025-11-25"}
TOOLS = [
 {"name":"wordstream_status","description":"Check local offline-engine readiness.",
  "inputSchema":{"type":"object","properties":{},"additionalProperties":False}},
 {"name":"wordstream_format_subtitles","description":"Validate cue timings and return SRT or VTT text without writing a file.",
  "inputSchema":{"type":"object","properties":{"format":{"enum":["srt","vtt"]},"cues":{"type":"array","maxItems":1000,"items":{"type":"object","properties":{"start":{"type":"number","minimum":0},"end":{"type":"number","minimum":0},"text":{"type":"string","maxLength":5000}},"required":["start","end","text"],"additionalProperties":False}}},"required":["format","cues"],"additionalProperties":False}},
]
TRANSCRIBE = {"name":"wordstream_transcribe_wav","description":"Transcribe a 16 kHz mono PCM WAV from the user-selected media directory; no internet. Returns text and timed segments.",
 "inputSchema":{"type":"object","properties":{"file":{"type":"string","description":"A relative .wav path under the allowed media directory."},"language":{"type":"string","default":"auto"}},"required":["file"],"additionalProperties":False}}

def timing(n,dot=False):
    ms=round(n*1000)
    return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d}{'.' if dot else ','}{ms%1000:03d}"

def subtitle(args):
    fmt,cues=args.get("format"),args.get("cues")
    if fmt not in ("srt","vtt") or not isinstance(cues,list) or not 0<len(cues)<=1000:
        raise WordstreamError("Specify srt or vtt and 1 to 1000 subtitle cues.")
    if any(not isinstance(c,dict) for c in cues):
        raise WordstreamError("Each cue needs start, end and text.")
    valid=[]
    size=0
    for c in cues:
        a,b,text=c.get("start"),c.get("end"),c.get("text")
        if any(type(t) not in (int,float) or not 0<=t<=7200 or not math.isfinite(t) for t in (a,b)):
            raise WordstreamError("Timestamps must be between 0 and 7200 seconds.")
        if b-a<.001 or not isinstance(text,str) or not 0<len(text.strip())<=5000:
            raise WordstreamError("A cue needs text and an end time after its start.")
        size+=len(text)
        if size>125_000: raise WordstreamError("Subtitle text is too large.")
        text="\n".join(l for l in text.strip().splitlines() if l.strip())
        if fmt=="vtt": text=text.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        valid.append((a,b,text))
    entries=[]
    for i,(a,b,text) in enumerate(sorted(valid),1):
        stamp=timing(a,fmt=="vtt")+" --> "+timing(b,fmt=="vtt")
        entries.append((f"{i}\n" if fmt=="srt" else "")+stamp+"\n"+text)
    return ("WEBVTT\n\n" if fmt=="vtt" else "")+"\n\n".join(entries)+"\n"

def input_wav(root, value):
    if not root or not isinstance(value,str) or not value or len(value)>512:
        raise WordstreamError("Choose an allowed relative WAV path.")
    path=Path(value)
    if path.is_absolute() or path.drive or ".." in path.parts:
        raise WordstreamError("Use a relative WAV path inside the allowed directory.")
    try:
        p=(root/path).resolve(strict=True)
        if not p.is_relative_to(root) or p.suffix.casefold()!=".wav" or not p.is_file() or p.stat().st_size>MAX_WAV:
            raise WordstreamError("Only small WAV files in the allowed directory can be opened.")
        with p.open("rb") as handle: data=handle.read(MAX_WAV+1)
        if len(data)>MAX_WAV: raise WordstreamError("WAV file exceeds the size limit.")
        return data
    except (OSError, RuntimeError, ValueError) as exc:
        raise WordstreamError("Could not open an allowed WAV file.") from exc

def content(value, error=False):
    return {"content":[{"type":"text","text":value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)}],
            "isError":error}

def handle(req, state, root):
    method=req.get("method")
    params=req.get("params") or {}
    if not isinstance(params,dict): raise WordstreamError("Invalid parameters.")
    if method=="initialize":
        state["init"]=True
        state["ready"]=False
        v=params.get("protocolVersion")
        return {"protocolVersion":v if isinstance(v,str) and v in VERSIONS else "2025-11-25","capabilities":{"tools":{}},"serverInfo":{"name":"ntk-wordstream","version":"1.0.0"}}
    if method=="notifications/initialized":
        state["ready"]=state["init"]
        return None
    if method=="ping": return {}
    if not state["ready"]: raise WordstreamError("Initialize the MCP session first.")
    if method=="tools/list": return {"tools":TOOLS+([TRANSCRIBE] if root else [])}
    if method!="tools/call": raise KeyError(method)
    name,args=params.get("name"),params.get("arguments")
    if args is None: args={}
    if not isinstance(args,dict): return content("Tool arguments must be an object.",True)
    try:
        if name=="wordstream_status":
            return content({"offlineReady":bool(executable() and model()),"fileReadingEnabled":bool(root)})
        if name=="wordstream_format_subtitles": return content(subtitle(args))
        if name=="wordstream_transcribe_wav" and root:
            lang=args.get("language","auto")
            if not isinstance(lang,str): raise WordstreamError("Use a language code or auto.")
            return content(local_transcribe(input_wav(root,args.get("file")),lang))
        raise WordstreamError("Tool unavailable. WAV access is disabled unless a folder was selected.")
    except WordstreamError as exc: return content(str(exc),True)

def respond(payload):
    sys.stdout.write(json.dumps(payload,ensure_ascii=True)+"\n");sys.stdout.flush()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-media-dir",type=Path,help="One folder you approve for read-only WAV access.")
    args=parser.parse_args()
    root=args.allow_media_dir.resolve(strict=True) if args.allow_media_dir else None
    if root and (not root.is_dir() or root==Path(root.anchor) or root==Path.home().resolve()):
        parser.error("Choose a dedicated media folder, not your home folder or a drive root.")
    state={"init":False,"ready":False}
    while raw:=sys.stdin.buffer.readline(1024*1024+1):
        if len(raw)>1024*1024:
            respond({"jsonrpc":"2.0","id":None,"error":{"code":-32600,"message":"Request too large."}}); break
        try: req=json.loads(raw)
        except ValueError:
            respond({"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Invalid JSON."}});continue
        if not isinstance(req,dict) or req.get("jsonrpc")!="2.0" or not isinstance(req.get("method"),str):
            respond({"jsonrpc":"2.0","id":None,"error":{"code":-32600,"message":"Invalid request."}});continue
        if "id" not in req and req["method"]!="notifications/initialized": continue
        out={"jsonrpc":"2.0","id":req.get("id")}
        try: out["result"]=handle(req,state,root)
        except WordstreamError as exc: out["error"]={"code":-32602,"message":str(exc)}
        except KeyError: out["error"]={"code":-32601,"message":"Method not found."}
        if "id" in req: respond(out)

if __name__=="__main__": main()
