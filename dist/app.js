import {MAX,DURATION,cleanMediaURL,mimeIsHTML,normalizeChunks,subtitles,vttSubtitles,countWords,validCues,encodeWav,WORKSPACE_DEFAULTS,workspacePreferences,audioClock} from "./core.mjs?v=4";
const $=id=>document.getElementById(id);
const forSources=[...document.querySelectorAll("[data-source]")];
const state={mode:"file",source:null,url:null,record:null,stream:null,fetcher:null,active:0,busy:false,chunks:[],duration:0,timer:null,backend:false,offline:false,providers:[]};
const player=$("player"), seek=$("seek"), playButton=$("playToggle");
const desktopSession=globalThis.__NTK_WORDSTREAM_DESKTOP_SESSION__;
const preferenceKey="ntk-wordstream-preferences-v1";
let prefs=workspacePreferences();
try{prefs=workspacePreferences(JSON.parse(localStorage.getItem(preferenceKey)||"null"));}catch{}
const fieldIds={theme:"prefTheme",speed:"prefSpeed",skip:"prefSkip",cueDuration:"prefDuration"};
function applyPreferences(){
  document.documentElement.dataset.theme=prefs.theme;
  for(const [key,id] of Object.entries(fieldIds))$(id).value=prefs[key];
  $("prefKeys").checked=prefs.shortcuts;
  player.playbackRate=Number(prefs.speed);
  $("speedBadge").textContent=Number(prefs.speed)+"×";
  $("skipBack").textContent="−"+prefs.skip+" s";
  $("skipForward").textContent="+"+prefs.skip+" s";
  $("skipBack").setAttribute("aria-label","Back "+prefs.skip+" seconds");
  $("skipForward").setAttribute("aria-label","Forward "+prefs.skip+" seconds");
}
function savePreferences(next){
  prefs=workspacePreferences(next);
  try{localStorage.setItem(preferenceKey,JSON.stringify(prefs));}catch{}
  applyPreferences();
}
for(const [key,id] of Object.entries(fieldIds))$(id).onchange=e=>savePreferences({...prefs,[key]:e.target.value});
$("prefKeys").onchange=e=>savePreferences({...prefs,shortcuts:e.target.checked});
$("resetSettings").onclick=()=>savePreferences(WORKSPACE_DEFAULTS);
$("openSettings").onclick=()=>$("settingsDialog").showModal();
$("openHelp").onclick=()=>$("helpDialog").showModal();
function updateTransport(){
  const hasSource=Boolean(state.source);
  const duration=state.duration>0?state.duration:0;
  const position=hasSource&&Number.isFinite(player.currentTime)?player.currentTime:0;
  $("playTime").textContent=audioClock(position);
  $("totalTime").textContent=duration?audioClock(duration):"—";
  seek.max=String(duration||1);
  seek.value=String(duration?Math.min(position,duration):0);
  seek.disabled=$("skipBack").disabled=$("skipForward").disabled=!hasSource||!duration;
  playButton.disabled=!hasSource;
  playButton.textContent=player.paused?"Play":"Pause";
  playButton.setAttribute("aria-label",player.paused?"Play audio":"Pause audio");
}
async function togglePlayback(){
  if(!state.source)return;
  if(!player.paused){player.pause();return;}
  try{await player.play();}catch{status("This browser could not play the recording. Try an MP3 or WAV file.");}
}
function jump(delta){
  if(!state.source||!state.duration)return;
  try{player.currentTime=Math.min(state.duration,Math.max(0,player.currentTime+delta));updateTransport();}catch{}
}
playButton.onclick=togglePlayback;
$("skipBack").onclick=()=>jump(-Number(prefs.skip));
$("skipForward").onclick=()=>jump(Number(prefs.skip));
seek.oninput=()=>{if(!seek.disabled){player.currentTime=Number(seek.value);$("playTime").textContent=audioClock(player.currentTime);}};
for(const event of ["timeupdate","play","pause","ended","seeking","loadeddata"])player.addEventListener(event,updateTransport);
player.onerror=()=>{if(state.source)status("The browser could not open this audio. Try an MP3 or WAV file.");};
document.addEventListener("keydown",e=>{
  if(!prefs.shortcuts||!state.source||e.repeat||e.altKey||e.ctrlKey||e.metaKey||
     document.querySelector("dialog[open]")||e.target.closest?.("input,button,textarea,select,a,summary,[contenteditable]"))return;
  if(e.code==="Space"){e.preventDefault();togglePlayback();}
  else if(e.code==="ArrowLeft"||e.code==="ArrowRight"){e.preventDefault();jump(Number(prefs.skip)*(e.code==="ArrowLeft"?-1:1));}
});
applyPreferences();updateTransport();
function status(s){$("status").textContent=s;}
const providerModel=()=>state.providers.find(x=>x.id===$("modelSelect").value);
function hideKey(){
  $("key").type="password";$("showKey").textContent="Show";$("showKey").setAttribute("aria-label","Show API key");
}
function clearProviderApproval(clearKey=true){$("consent").checked=false;if(clearKey){$("key").value="";hideKey();}}
$("showKey").onclick=()=>{
  if($("key").type==="text")hideKey();
  else{$("key").type="text";$("showKey").textContent="Hide";$("showKey").setAttribute("aria-label","Hide API key");}
};
function populateProviderOptions(){
  const providers=[...new Set(state.providers.map(x=>x.provider))];
  $("providerSelect").replaceChildren(...providers.map(x=>new Option(x,x)));
  providerChanged();
}
function providerChanged(){
  $("modelSelect").replaceChildren(...state.providers.filter(x=>x.provider===$("providerSelect").value).map(x=>new Option(x.label,x.id)));
  refreshModel();
}
function refreshLanguages(){
  const remote=$("engine").value==="provider", pick=providerModel();
  for(const o of $("language").options)
    o.disabled=Boolean(remote&&pick&&!pick.languages.includes(o.value||"auto"));
  if($("language").selectedOptions[0]?.disabled)$("language").value="";
}
function refreshModel(){
  const pick=providerModel();
  clearProviderApproval();
  $("modelNote").textContent=pick?pick.notice+" Decoded WAV limit: "+Math.floor(pick.limit/1048576)+" MiB.":"Select a provider and model.";
  $("keyLabel").textContent=(pick?.provider||"Provider")+" API key (this tab only)";
  $("consentText").textContent="Send this recording to "+(pick?.provider||"the selected provider")+" with the model above. I accept any charges.";
  refreshLanguages();controls();
}
function controls(){
  const locking=state.busy||!!state.record, engine=$("engine").value, verified=validCues(state.chunks);
  forSources.forEach(b=>{b.disabled=locking;b.setAttribute("aria-pressed",String(b.dataset.source===state.mode));});
  for(const s of ["file","url","mic"]) $(s+"-pane").hidden=s!==state.mode;
  $("sample").disabled=locking;$("file").disabled=locking;$("url").disabled=locking;$("fetch").disabled=locking;
  $("record").disabled=state.busy;$("language").disabled=locking;
  $("engine").disabled=locking;
  $("transcribe").hidden=engine==="manual";
  $("transcribe").disabled=!state.source||locking||(engine==="local"&&!state.offline)||(engine==="provider"&&(!providerModel()||!$("consent").checked||!$("key").value.trim()));
  $("provider").hidden=engine!=="provider";
  $("languageGroup").hidden=engine==="manual";
  $("modeBadge").textContent={manual:"Manual",local:"Offline",provider:"Online"}[engine];
  $("engineState").textContent=engine==="provider"?"Provider selected":state.offline?"Offline ready":"Manual ready";
  $("showKey").disabled=$("key").disabled=$("consent").disabled=$("providerSelect").disabled=$("modelSelect").disabled=locking;
  $("addCue").disabled=locking;
  $("cancel").hidden=!state.busy;$("progress").hidden=!state.busy;
  const text=$("output").value,n=countWords(text);
  $("words").textContent=n+(n===1?" word":" words");
  $("copy").disabled=$("text").disabled=n===0;
  $("srt").disabled=$("vtt").disabled=$("copyCues").disabled=!verified || locking;
  $("segments").textContent=state.chunks.length?state.chunks.length+" timed segment"+(state.chunks.length===1?"":"s"):"No timestamps yet";
  $("cueStatus").textContent=state.chunks.length&&!verified?"Fill in text and set an end time after the start for every subtitle.":"";
  if(state.duration)$("cueStatus").textContent+=state.chunks.some(c=>c.end>state.duration+.02)?" Some subtitles extend beyond the current recording.":"";
  $("cueStatus").hidden=!$("cueStatus").textContent;
  $("cueEmpty").hidden=state.chunks.length>0;
}
function clearSource(){
  state.source=null;state.duration=0;clearProviderApproval(false);
  if(state.url)URL.revokeObjectURL(state.url);
  state.url=null;$("player").pause();$("player").removeAttribute("src");$("player").load();
  $("loaded").hidden=true;updateTransport();controls();
}
function engineChanged(){
 const mode=$("engine").value;
 $("engineHint").textContent={
   manual:"Play the recording, type what you hear and add times for subtitles.",
   local:"The recording is processed offline by Whisper.cpp on this computer. No key or internet is needed once set up.",
   provider:"Choose a provider and paste its API key. Free quota and credits depend on the account. There is no automatic fallback."
 }[mode];
 clearProviderApproval();
 if(mode==="provider")refreshModel();else{refreshLanguages();controls();}
}
function renderCues(){
 const root=$("cues");root.replaceChildren();
 state.chunks.forEach((cue,i)=>{
   const row=document.createElement("div");row.className="cue";
   const title=document.createElement("strong");title.textContent="Subtitle "+(i+1);row.append(title);
   const times=document.createElement("div");times.className="cue-times";
   for(const [key,label] of [["start","Starts at (sec)"],["end","Ends at (sec)"]]){
     const wrap=document.createElement("div"), lbl=document.createElement("label"), n=document.createElement("input"), here=document.createElement("button");
     n.id="cue-"+i+"-"+key;n.type="number";n.min="0";n.step=".01";n.value=Number.isFinite(cue[key])?cue[key]:"";
     lbl.htmlFor=n.id;lbl.textContent=label;
     n.oninput=()=>{cue[key]=n.valueAsNumber;controls();};
     here.type="button";here.textContent="Use playhead";here.setAttribute("aria-label","Use playhead for "+label+" on subtitle "+(i+1));
     here.disabled=!state.source;
     here.onclick=()=>{cue[key]=Math.round($("player").currentTime*100)/100;n.value=cue[key];controls();};
     wrap.append(lbl,n,here);times.append(wrap);
   }
   const txt=document.createElement("textarea"),lbl=document.createElement("label"), remove=document.createElement("button");
   txt.id="cue-"+i+"-text";txt.rows=2;txt.maxLength=5000;txt.value=cue.text; lbl.htmlFor=txt.id;lbl.textContent="Subtitle text";
   txt.oninput=()=>{cue.text=txt.value;controls();};
   remove.type="button";remove.textContent="Remove subtitle";
   remove.onclick=()=>{state.chunks.splice(i,1);renderCues();};
   row.append(times,lbl,txt,remove);root.append(row);
 });
 controls();
}
$("addCue").onclick=()=>{
  const last=state.chunks.at(-1), play=$("player").currentTime;
  const start=state.source&&Number.isFinite(play)?Math.round(play*100)/100:last?.end||0;
  const length=Number(prefs.cueDuration);
  state.chunks.push({start,end:Math.round((state.duration&&start<state.duration?Math.min(state.duration,start+length):start+length)*100)/100,text:""});
  renderCues();$("cue-"+(state.chunks.length-1)+"-text").focus();
};
$("copyCues").onclick=()=>{
  if($("output").value.trim()&&!window.confirm("Replace the transcript with the timed subtitle text?"))return;
  $("output").value=[...state.chunks].sort((a,b)=>a.start-b.start).map(c=>c.text.trim()).join("\n");
  controls();status("Subtitle text copied into the transcript.");
};
$("engine").onchange=engineChanged;$("key").oninput=()=>{clearProviderApproval(false);controls();};$("consent").onchange=controls;
$("providerSelect").onchange=providerChanged;$("modelSelect").onchange=refreshModel;
$("language").onchange=()=>{clearProviderApproval(false);controls();};
function setMediaDuration(){if(state.source&&Number.isFinite(player.duration)&&player.duration>0)state.duration=player.duration;updateTransport();controls();}
player.addEventListener("loadedmetadata",setMediaDuration);player.addEventListener("durationchange",setMediaDuration);
(async ()=>{
 try{
   const r=await fetch("./api/status",{cache:"no-store"});
   const s=r.ok&&r.headers.get("content-type")?.includes("application/json")?await r.json():null;
   state.providers=Array.isArray(s?.providers)?s.providers:[];
   state.backend=s?.app==="ntk-wordstream"&&state.providers.length>0;
   state.offline=s?.app==="ntk-wordstream"&&s.offlineReady;
 }catch{}
 if(state.backend)populateProviderOptions();
 $("engine").querySelector('[value="local"]').disabled=!state.offline;
 $("engine").querySelector('[value="provider"]').disabled=!state.backend;
 if(!state.offline)$("engineHint").textContent+=" Offline automatic mode becomes available after local setup.";
 controls();
})();
function audioSource(blob,name,knownDuration=0){
  if(!blob.size||blob.size>MAX){status("Choose a nonempty file up to 60 MiB.");return;}
  clearSource();
  state.source={blob,name};state.duration=knownDuration;state.url=URL.createObjectURL(blob);
  player.src=state.url;player.playbackRate=Number(prefs.speed);$("name").textContent=name;$("loaded").hidden=false;updateTransport();
  status($("engine").value==="manual"?"Audio ready. Play it and type what you hear.":"Audio ready. Select Transcribe audio.");renderCues();
}
for(const b of forSources)b.onclick=()=>{
  if(state.mode===b.dataset.source)return;
  state.mode=b.dataset.source;clearSource();status("Choose audio in this tab.");controls();
};
$("file").onchange=e=>{
  const file=e.target.files[0]; if(file&&!state.busy)audioSource(file,file.name);
  e.target.value="";
};
$("drop").ondragover=e=>{e.preventDefault();if(!state.busy)e.currentTarget.classList.add("over");};
$("drop").ondragleave=e=>e.currentTarget.classList.remove("over");
$("drop").ondrop=e=>{
  e.preventDefault();e.currentTarget.classList.remove("over");
  const file=e.dataTransfer.files[0];if(file&&!state.busy)audioSource(file,file.name);
};
function startWork(){state.active+=1;state.busy=true;$("progress").removeAttribute("value");controls();return state.active;}
function endWork(active){if(state.active!==active)return false;state.busy=false;state.fetcher=null;controls();return true;}
$("cancel").onclick=()=>{
  state.active+=1;state.fetcher?.abort();
  state.fetcher=null;state.busy=false;status("Stopped waiting. An automatic request already sent may still finish.");controls();
};
$("fetch").onclick=async ()=>{
  let url;
  try{url=cleanMediaURL($("url").value.trim());}catch(e){status(e.message);return;}
  clearSource();
  const active=startWork(), abort=new AbortController();state.fetcher=abort;
  status("Downloading audio from the link…");
  const timeout=setTimeout(()=>abort.abort(),60000);
  try{
    const response=await fetch(url,{mode:"cors",credentials:"omit",referrerPolicy:"no-referrer",signal:abort.signal});
    if(!response.ok)throw new Error("The media host returned HTTP "+response.status+".");
    if(mimeIsHTML(response.headers.get("content-type")||""))throw new Error("That is a webpage, not a direct media URL.");
    const length=Number(response.headers.get("content-length"));
    if(length>MAX)throw new Error("The linked file is larger than 60 MiB.");
    let blob;
    if(response.body){
      const reader=response.body.getReader(), chunks=[];
      let size=0;
      while(true){
        const {done,value}=await reader.read();if(done)break;
        size+=value.byteLength;if(size>MAX){await reader.cancel();throw new Error("The linked file is larger than 60 MiB.");}
        chunks.push(value);
        if(length>0)$("progress").value=Math.min(100,size*100/length);
      }
      blob=new Blob(chunks,{type:response.headers.get("content-type")||""});
    }else blob=await response.blob();
    if(endWork(active))audioSource(blob,url.pathname.split("/").filter(Boolean).at(-1)||"Linked audio");
  }catch(err){
    if(endWork(active))status(err.name==="AbortError"?"Download timed out. Try uploading the file.":err instanceof TypeError?"The browser couldn’t read that link. Try a CORS-enabled direct media link or upload the file.":err.message);
  }finally{clearTimeout(timeout);}
};
$("sample").onclick=async ()=>{
  const active=startWork();
  try{
    const r=await fetch("./sample.wav");if(!r.ok)throw new Error("Sample audio isn’t available. Choose a file instead.");
    const blob=await r.blob();if(endWork(active))audioSource(blob,"Wordstream sample.wav");
  }catch(e){if(endWork(active))status(e.message);}
};
$("url").onkeydown=e=>{if(e.key==="Enter"&&!state.busy)$("fetch").click();};
$("record").onclick=async ()=>{
  if(state.record){if(state.record.state==="recording")state.record.stop();return;}
  if(!navigator.mediaDevices?.getUserMedia||typeof MediaRecorder!=="function"){status("Microphone recording requires a supported browser on HTTPS or localhost.");return;}
  $("record").disabled=true;
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:true});
    if(state.mode!=="mic"){stream.getTracks().forEach(t=>t.stop());return;}
    let rec;
    try{rec=new MediaRecorder(stream);}catch(e){stream.getTracks().forEach(t=>t.stop());throw e;}
    clearSource();
    let parts=[], size=0, failed=false, started=Date.now();
    const cleanup=()=>{
      clearInterval(state.timer);state.timer=null;stream.getTracks().forEach(t=>t.stop());state.record=null;state.stream=null;
      $("record").textContent="●  Start recording";$("record").classList.remove("live");controls();
    };
    rec.ondataavailable=e=>{
      if(!e.data.size||failed)return;
      size+=e.data.size;
      if(size>MAX){failed=true;if(rec.state==="recording")rec.stop();status("The recording reached the 60 MiB limit.");return;}
      parts.push(e.data);
    };
    rec.onerror=()=>{failed=true;cleanup();status("Microphone recording stopped unexpectedly.");};
    rec.onstop=()=>{cleanup();if(!failed)audioSource(new Blob(parts,{type:rec.mimeType}),"Microphone recording",(Date.now()-started)/1000);};
    rec.start(500);state.record=rec;state.stream=stream;
    $("record").textContent="■  Stop recording";$("record").classList.add("live");$("clock").textContent="0:00";status("Recording…");
    state.timer=setInterval(()=>{
      const sec=Math.floor((Date.now()-started)/1000);
      $("clock").textContent=Math.floor(sec/60)+":"+String(sec%60).padStart(2,"0");
      if(sec>=DURATION&&rec.state==="recording")rec.stop();
    },250);
  }catch(e){status(e.name==="NotAllowedError"?"Microphone permission wasn’t granted.":e.message);}
  finally{controls();}
};
async function decode(blob){
  const Offline=window.OfflineAudioContext||window.webkitOfflineAudioContext;
  const Audio=window.AudioContext||window.webkitAudioContext;
  if(!Offline||!Audio)throw new Error("This browser can’t decode audio. Try current Chrome or Edge.");
  const audio=new Audio();
  try{
    let decoded;
    try{decoded=await audio.decodeAudioData(await blob.arrayBuffer());}
    catch{throw new Error("This format didn’t decode. Try an MP3 or a WAV file.");}
    if(decoded.duration>DURATION)throw new Error("Use a recording no longer than 20 minutes. Split longer files into shorter pieces.");
    const offline=new Offline(1,Math.max(1,Math.ceil(decoded.duration*16000)),16000);
    const source=offline.createBufferSource();source.buffer=decoded;source.connect(offline.destination);source.start();
    const rendered=await offline.startRendering();
    return {samples:rendered.getChannelData(0).slice(),duration:decoded.duration};
  }finally{await audio.close().catch(()=>{});}
}
$("transcribe").onclick=async ()=>{
  const mode=$("engine").value;
  const pick=mode==="provider"?providerModel():null;
  if(!state.source||state.busy||mode==="manual"||(mode==="provider"&&(!pick||!$("consent").checked||!$("key").value.trim())))return;
  if(($("output").value.trim()||state.chunks.length)&&!window.confirm("Replace your current transcript and subtitles with the automatic result?"))return;
  const source=state.source, run=startWork(), abort=new AbortController();
  state.fetcher=abort;
  const provider=mode==="provider", language=$("language").value||"auto", key=provider?$("key").value.trim():"";
  try{
    status("Preparing the audio on your device…");
    const {samples,duration}=await decode(source.blob);
    if(run!==state.active)return;
    const wav=encodeWav(samples);
    if(provider&&wav.byteLength>pick.limit)throw new Error("This recording is too large for the selected model. Split it or choose Offline.");
    const headers={"Content-Type":"audio/wav","X-Wordstream-Intent":"transcribe","X-Wordstream-Language":language};
    if(typeof desktopSession==="string")headers["X-Wordstream-Session"]=desktopSession;
    if(provider){
      headers["X-Wordstream-Key"]=key;
      headers["X-Wordstream-Model"]=pick.id;
      headers["X-Wordstream-Consent"]="send-and-bill:"+pick.id;
      clearProviderApproval();
    }
    status(provider?"Sending audio to "+pick.provider+" for transcription…":"Transcribing offline on this computer…");
    const response=await fetch("./api/transcribe/"+mode,{method:"POST",headers,body:wav,signal:abort.signal,credentials:"omit"});
    const result=await response.json();
    if(run!==state.active)return;
    if(!response.ok)throw new Error(result.error||"Transcription failed.");
    state.duration=duration;updateTransport();
    state.chunks=normalizeChunks(result.chunks,duration);
    $("output").value=String(result.text??"").trim();
    endWork(run);renderCues();
    status($("output").value?(provider&&!state.chunks.length?"Transcript ready. The provider did not return timing. Add subtitles manually.":"Transcript ready. Review it before sharing."):"No speech recognized. Try clearer audio or set the spoken language.");
  }catch(err){if(endWork(run))status(err instanceof TypeError?"The local service could not be reached. Make sure Wordstream is still running.":err.message);}
};
function download(text,ext,type){
  const url=URL.createObjectURL(new Blob([text],{type}));
  const a=document.createElement("a"), name=(state.source?.name||"wordstream").replace(/\.[^.]+$/,"").replace(/[^\p{L}\p{N}_-]+/gu,"-").slice(0,65);
  a.href=url;a.download=(name||"wordstream")+"-transcript."+ext;
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$("output").oninput=controls;
$("copy").onclick=async ()=>{try{await navigator.clipboard.writeText($("output").value);status("Copied transcript.");}catch{$("output").focus();$("output").select();status("Text selected. Press Ctrl+C or use your device’s Copy command.");}};
$("text").onclick=()=>download($("output").value,"txt","text/plain;charset=utf-8");
$("srt").onclick=()=>download(subtitles(state.chunks),"srt","application/x-subrip;charset=utf-8");
$("vtt").onclick=()=>download(vttSubtitles(state.chunks),"vtt","text/vtt;charset=utf-8");
let install;
window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();if(!desktopSession){install=e;$("install").hidden=false;}});
$("install").onclick=async()=>{if(install){await install.prompt();install=null;$("install").hidden=true;}};
window.addEventListener("appinstalled",()=>{$("install").hidden=true;});
window.addEventListener("pagehide",()=>{state.stream?.getTracks().forEach(t=>t.stop());});
if(!desktopSession&&"serviceWorker"in navigator)navigator.serviceWorker.register("./sw.js").catch(()=>{});
controls();
