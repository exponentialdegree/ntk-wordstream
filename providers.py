"""Wordstream API adapters. Credentials and audio go only to the selected HTTPS service."""
import base64
import http.client
import json
import math
import re
import ssl
import time
import uuid
from urllib.parse import urlencode, urlsplit

from engine import LANGUAGES, WordstreamError, api_key_valid, clean_result, pcm_duration

MIB = 1024 * 1024
RESPONSE_LIMIT = 16 * MIB
COMMON = {"auto", "en", "fr", "es", "ar", "pt", "de"}
GEMINI_LANG = {"ha":"ha-NG","en":"en-US","fr":"fr-FR","es":"es-ES","ar":"ar-EG","pt":"pt-BR","sw":"sw-KE","de":"de-DE"}
# Models, host names, and paths are selected locally from this table. They never come from request URLs.
OPTIONS = {
    "groq-turbo": dict(service="groq", provider="Groq", label="Whisper Large V3 Turbo · free quota", model="whisper-large-v3-turbo", limit=24*MIB, langs=LANGUAGES, notice="Start here for speed. Free quota is subject to your account limits; paid accounts may incur charges."),
    "groq-v3": dict(service="groq", provider="Groq", label="Whisper Large V3 · free quota", model="whisper-large-v3", limit=24*MIB, langs=LANGUAGES, notice="The larger model may be preferable for difficult audio. Free quota is subject to your account limits; paid accounts may incur charges."),
    "openrouter-fish": dict(service="openrouter", provider="OpenRouter", label="Fish Audio Transcribe 2 Pro · free model", model="fish-audio/transcribe-2-pro:free", limit=13*MIB, langs={"auto"}, notice="The listed free model can have quotas or become unavailable. Wordstream won't switch you to a paid model. Text only; add subtitle times manually."),
    "openrouter-whisper": dict(service="openrouter", provider="OpenRouter", label="Whisper 1 · paid model", model="openai/whisper-1", limit=13*MIB, langs=LANGUAGES, notice="This is a paid OpenRouter model. OpenRouter can manage its own upstream routing; Wordstream never selects a different model."),
    "gemini-transcribe": dict(service="gemini", provider="Google Gemini", label="Gemini 3.5 Transcribe · free tier", model="gemini-3.5-transcribe", limit=13*MIB, langs={"auto",*GEMINI_LANG}, notice="Your eligible Gemini free tier has limits. Google can use data sent on its free tier to improve products. Word timings come from the speech model; review them before publishing."),
    "deepgram-nova3": dict(service="deepgram", provider="Deepgram", label="Nova-3 · starter credits", model="nova-3", limit=24*MIB, langs=COMMON, notice="New accounts may get one-time starter credits. This is not an unlimited or renewable free tier. Charges may apply on a paid account."),
    "assemblyai-u2": dict(service="assemblyai", provider="AssemblyAI", label="Universal-2 · starter credits", model="universal-2", limit=24*MIB, langs=COMMON|{"ha","sw","yo"}, notice="New accounts may get limited starter credits. This mode uploads a file and checks an online job; stopping your local wait does not cancel or delete the provider's copy."),
    "openai-whisper": dict(service="openai", provider="OpenAI", label="Whisper 1 · paid API", model="whisper-1", limit=24*MIB, langs=LANGUAGES, notice="OpenAI API charges may apply. A ChatGPT subscription does not include API usage."),
}

def options_for_ui():
    return [{"id":k,"provider":v["provider"],"label":v["label"],"limit":v["limit"],"languages":sorted(v["langs"]),"notice":v["notice"]} for k,v in OPTIONS.items()]

def upload_limit(option):
    selected=OPTIONS.get(option)
    if not selected: raise WordstreamError("Select a supported provider and model.")
    return selected["limit"]

def multipart_audio(audio, fields):
    boundary = "ntk-" + uuid.uuid4().hex
    def part(name,value):
        return f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    parts=[part(name,value) for name,value in fields]
    parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="audio.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),audio,f"\r\n--{boundary}--\r\n".encode()])
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"

def request(host,path,method,body,headers,timeout=150):
    """TLS validation, no redirects or retries, no provider error payload echoed."""
    conn = http.client.HTTPSConnection(host, context=ssl.create_default_context(), timeout=timeout)
    try:
        conn.request(method,path,body,headers)
        result=conn.getresponse()
        if not 200<=result.status<300:
            if result.status==429:
                msg="The provider reports a rate limit or quota limit. Try later or choose another provider yourself."
            elif result.status in (401,403):
                msg="The provider rejected this key or model access. Check your account."
            elif result.status==402:
                msg="The provider reports insufficient credits or billing required. Wordstream did not switch to another mode."
            else:
                msg=f"The provider returned HTTP {result.status}. Check its model limits and account settings."
            raise WordstreamError(msg)
        data=result.read(RESPONSE_LIMIT+1)
        if not data or len(data)>RESPONSE_LIMIT: raise WordstreamError("The provider returned an empty or oversized response.")
        payload=json.loads(data)
        if not isinstance(payload,dict): raise WordstreamError("The provider returned an unexpected response.")
        return payload
    except (OSError,http.client.HTTPException,ValueError):
        raise WordstreamError("Could not obtain a valid response from the selected provider. No retry was sent.") from None
    finally:
        conn.close()

def text_and_segments(text, segments, duration):
    if not isinstance(text,str):
        text=None
    if not isinstance(segments,list):
        if text is None: raise WordstreamError("The provider did not return transcription text or timings.")
        segments=[]
    r=clean_result({"text":text,"segments":segments},duration)
    return {**r,"timing":"provider" if r["chunks"] else "none"}

def val_seconds(value, unit="s"):
    if type(value) not in (int,float,str): return None
    if unit=="duration":
        if not isinstance(value,str) or not re.fullmatch(r'\d+(?:\.\d+)?s',value): return None
        value=value[:-1]
    try: result=float(value)
    except (OverflowError,ValueError): return None
    if not math.isfinite(result) or result<0: return None
    return result/1000 if unit=="ms" else result

def word_cues(words, unit="s", start="start", end="end", text="text"):
    """Group provider-measured word boundaries into editable caption cues."""
    if not isinstance(words,list): return []
    groups=[];active=None
    for word in words:
        if not isinstance(word,dict): continue
        a,b=val_seconds(word.get(start),unit),val_seconds(word.get(end),unit)
        t=word.get(text)
        if a is None or b is None or b<=a or not isinstance(t,str) or not t.strip(): continue
        t=t.strip()
        if active and (b-active["start"]>5 or a-active["end"]>.7 or len(active["text"])+len(t)>66):
            groups.append(active);active=None
        if active:
            active["end"]=max(active["end"],b)
            active["text"]+=" "+t
        else:
            active={"start":a,"end":b,"text":t}
        if t.endswith((".","?","!","。","！","？")):
            groups.append(active);active=None
    if active: groups.append(active)
    return groups

def whisper(data,key,language,choice,duration):
    addresses={"groq":("api.groq.com","/openai/v1/audio/transcriptions"),
               "openai":("api.openai.com","/v1/audio/transcriptions")}
    host,path=addresses[choice["service"]]
    fields=[("model",choice["model"]),("response_format","verbose_json"),("timestamp_granularities[]","segment")]
    if language!="auto": fields.append(("language",language))
    body,kind=multipart_audio(data,fields)
    reply=request(host,path,"POST",body,{"Authorization":"Bearer "+key,"Content-Type":kind})
    return text_and_segments(reply.get("text"),reply.get("segments"),duration)

def openrouter(data,key,language,choice,duration):
    text_only=choice["model"].endswith(":free")
    params={"model":choice["model"],"input_audio":{"format":"wav","data":base64.b64encode(data).decode("ascii")},
            "response_format":"json" if text_only else "verbose_json"}
    if not text_only: params["timestamp_granularities"]=["word"]
    if language!="auto": params["language"]=language
    reply=request("openrouter.ai","/api/v1/audio/transcriptions","POST",json.dumps(params).encode(),
                  {"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    words=reply.get("words")
    normalized=[{**w,"text":w.get("text") or w.get("word")} for w in words if isinstance(w,dict)] if isinstance(words,list) else []
    segments=reply.get("segments") or word_cues(normalized)
    return text_and_segments(reply.get("text"),segments,duration)

def gemini(data,key,language,choice,duration):
    configuration={"mode":{"type":"verbatim","timestamp_granularities":["word"]}}
    if language!="auto": configuration["language_codes"]=[GEMINI_LANG[language]]
    payload={"model":choice["model"],"store":False,
             "input":[{"type":"audio","mime_type":"audio/wav","data":base64.b64encode(data).decode("ascii")}],
             "generation_config":{"transcription_config":configuration}}
    reply=request("generativelanguage.googleapis.com","/v1beta/interactions","POST",json.dumps(payload).encode(),{
        "x-goog-api-key":key,"Content-Type":"application/json","Api-Revision":"2026-05-20"})
    if reply.get("status") not in (None,"completed"):
        raise WordstreamError("Google Gemini did not complete the transcription.")
    texts=[];words=[]
    for step in reply.get("steps") or []:
        if not isinstance(step,dict) or step.get("type")!="model_output": continue
        for content in step.get("content") or []:
            if not isinstance(content,dict) or content.get("type")!="text": continue
            if isinstance(content.get("text"),str): texts.append(content["text"])
            for annotation in content.get("annotations") or []:
                if isinstance(annotation,dict) and annotation.get("type")=="word_info":
                    words.append(annotation)
    cues=word_cues(words,"duration","start_offset","end_offset")
    return text_and_segments("\n".join(texts) if texts else reply.get("output_text"),cues or None,duration)

def deepgram(data,key,language,choice,duration):
    params={"model":choice["model"],"smart_format":"true","utterances":"true","language":"multi" if language=="auto" else language}
    reply=request("api.deepgram.com","/v1/listen?"+urlencode(params),"POST",data,
                  {"Authorization":"Token "+key,"Content-Type":"audio/wav"})
    results=reply.get("results")
    if not isinstance(results,dict):
        raise WordstreamError("Deepgram did not return recognition results.")
    try: alt=results["channels"][0]["alternatives"][0]
    except (KeyError,IndexError,TypeError): alt={}
    units=results.get("utterances") or []
    cues=[{"start":p.get("start"),"end":p.get("end"),"text":p.get("transcript")} for p in units if isinstance(p,dict)]
    if not cues:
        words=alt.get("words") or []
        cues=word_cues([{"start":w.get("start"),"end":w.get("end"),"text":w.get("punctuated_word") or w.get("word")} for w in words if isinstance(w,dict)])
    return text_and_segments(alt.get("transcript"),cues,duration)

def assemblyai(data,key,language,choice,duration):
    host="api.assemblyai.com"
    auth={"Authorization":key}
    downloaded=request(host,"/v2/upload","POST",data,{**auth,"Content-Type":"application/octet-stream"})
    url=downloaded.get("upload_url")
    try: u=urlsplit(url) if isinstance(url,str) else None
    except ValueError: u=None
    # Only resubmit the documented provider upload address to the same provider. Never fetch it.
    if not u or u.scheme!="https" or u.netloc!="cdn.assemblyai.com" or not u.path.startswith("/upload/") or u.fragment:
        raise WordstreamError("AssemblyAI did not return its expected upload address. No transcription job was submitted.")
    options={"audio_url":url,"speech_models":[choice["model"]]}
    if language=="auto": options["language_detection"]=True
    else: options["language_code"]=language
    reply=request(host,"/v2/transcript","POST",json.dumps(options).encode(),{**auth,"Content-Type":"application/json"})
    job_id=reply.get("id")
    if not isinstance(job_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}",job_id):
        raise WordstreamError("AssemblyAI returned an invalid job ID.")
    until=time.monotonic()+180
    while True:
        progress=reply.get("status")
        if progress=="completed":
            units=word_cues(reply.get("words"),"ms")
            return text_and_segments(reply.get("text"),units,duration)
        if progress=="error":
            raise WordstreamError("AssemblyAI reported a failed transcription job.")
        if progress not in ("queued","processing"):
            raise WordstreamError("AssemblyAI returned an unexpected job status.")
        if time.monotonic()+2>=until:
            raise WordstreamError("Wordstream stopped waiting for AssemblyAI. The job may still be running.")
        time.sleep(2)
        reply=request(host,"/v2/transcript/"+job_id,"GET",None,auth,timeout=max(1,min(20,until-time.monotonic())))

def remote_transcribe(data,key,language,option):
    choice=OPTIONS.get(option)
    if not choice:
        raise WordstreamError("Select a supported provider and model.")
    if not api_key_valid(key):
        raise WordstreamError("Enter the API key for the selected provider.")
    if language not in choice["langs"]:
        raise WordstreamError("Choose a language supported by this model or use Detect automatically.")
    if not 0<len(data)<=choice["limit"]:
        raise WordstreamError(f"This model accepts up to {choice['limit']//MIB} MiB of decoded WAV in Wordstream. Split the recording or choose Offline.")
    duration=pcm_duration(data)
    fn={"openai":whisper,"groq":whisper,"openrouter":openrouter,"gemini":gemini,"deepgram":deepgram,"assemblyai":assemblyai}[choice["service"]]
    try:
        return fn(data,key,language,choice,duration)
    except (AttributeError,KeyError,TypeError,IndexError,OverflowError):
        raise WordstreamError("The selected provider returned an unexpected response format. No fallback was used.") from None
