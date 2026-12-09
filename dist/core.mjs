export const MAX = 60 * 1024 * 1024;
export const DURATION = 1200;
export function cleanMediaURL(s) {
  let url;
  try { url = new URL(s); } catch { throw new Error("Enter a full HTTPS link to the audio file."); }
  if (url.protocol !== "https:" || url.username || url.password) throw new Error("Use an HTTPS link without login details in the URL.");
  return url;
}
export function mimeIsHTML(t) { return /(?:text\/html|application\/xhtml\+xml)/i.test(t); }
export function formatTime(seconds) {
  const ms = Math.max(0, Math.round(seconds * 1000));
  return [Math.floor(ms/3600000),Math.floor(ms/60000)%60,Math.floor(ms/1000)%60].map(x=>String(x).padStart(2,"0")).join(":")+","+String(ms%1000).padStart(3,"0");
}
export function normalizeChunks(input, duration) {
  return (Array.isArray(input)?input:[]).flatMap((c,i,all)=>{
    const a=c?.timestamp?.[0], b=c?.timestamp?.[1] ?? all[i+1]?.timestamp?.[0] ?? duration;
    const text=typeof c?.text==="string"?c.text.trim():"";
    if(!text||!Number.isFinite(a)||!Number.isFinite(b))return [];
    const start=Math.max(0,Math.min(a,duration)), end=Math.min(b,duration);
    return end>start && end-start>=.001?[{start,end,text}]:[];
  }).sort((a,b)=>a.start-b.start);
}
export function subtitles(chunks) {
  return [...chunks].sort((a,b)=>a.start-b.start).map(({start,end,text},i)=>(i+1)+"\n"+formatTime(start)+" --> "+formatTime(end)+"\n"+text).join("\n\n")+"\n";
}
export function countWords(text){return text.trim().split(/\s+/).filter(Boolean).length;}
export function validCues(chunks) {
  return Boolean(chunks.length)&&chunks.every(c=>Number.isFinite(c.start)&&Number.isFinite(c.end)&&c.start>=0&&c.end-c.start>=.001&&c.end<=7200&&c.text.trim());
}
export function vttSubtitles(chunks) {
  const escape=s=>s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  return "WEBVTT\n\n"+[...chunks].sort((a,b)=>a.start-b.start).map(({start,end,text})=>formatTime(start).replace(",",".")+" --> "+formatTime(end).replace(",",".")+"\n"+escape(text)).join("\n\n")+"\n";
}
export function encodeWav(samples) {
  const buf=new ArrayBuffer(44+samples.length*2), v=new DataView(buf);
  const letters=(offset,s)=>[...s].forEach((x,i)=>v.setUint8(offset+i,x.charCodeAt(0)));
  letters(0,"RIFF");v.setUint32(4,36+samples.length*2,true);letters(8,"WAVE");letters(12,"fmt ");
  v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);
  v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);letters(36,"data");v.setUint32(40,samples.length*2,true);
  samples.forEach((x,i)=>{const f=Math.max(-1,Math.min(1,x));v.setInt16(44+i*2,f<0?f*32768:f*32767,true);});
  return buf;
}
export const WORKSPACE_DEFAULTS=Object.freeze({theme:"system",speed:"1",skip:"5",cueDuration:"2",shortcuts:false});
export function workspacePreferences(value){
  const p=value&&typeof value==="object"?value:{};
  return {
    theme:["system","dark","light"].includes(p.theme)?p.theme:WORKSPACE_DEFAULTS.theme,
    speed:[".5",".75","1","1.25","1.5","2"].includes(p.speed)?p.speed:WORKSPACE_DEFAULTS.speed,
    skip:["3","5","10","15"].includes(p.skip)?p.skip:WORKSPACE_DEFAULTS.skip,
    cueDuration:["1","2","3","5"].includes(p.cueDuration)?p.cueDuration:WORKSPACE_DEFAULTS.cueDuration,
    shortcuts:p.shortcuts===true
  };
}
export function audioClock(seconds){
  const s=Number.isFinite(seconds)&&seconds>=0?Math.floor(seconds):0;
  const m=Math.floor(s/60);
  return (m<60?String(m):Math.floor(m/60)+":"+String(m%60).padStart(2,"0"))+":"+String(s%60).padStart(2,"0");
}
