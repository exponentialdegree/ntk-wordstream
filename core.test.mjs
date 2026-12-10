import assert from "node:assert/strict";
import {test} from "node:test";
import {cleanMediaURL,mimeIsHTML,formatTime,normalizeChunks,subtitles,countWords} from "./dist/core.mjs";
test("accepts clean HTTPS direct URLs; rejects local schemes and embedded credentials",()=>{
  assert.equal(cleanMediaURL("https://example.org/audio.wav").protocol,"https:");
  for(const url of ["javascript:x","file:///x","https://alice:bob@example.org/x","http://example.org/x","example.org/x"])assert.throws(()=>cleanMediaURL(url));
});
test("detects HTML, finds time-bounded speech segments, emits SRT",()=>{
  assert.ok(mimeIsHTML("text/html; charset=utf-8"));
  assert.equal(mimeIsHTML("audio/webm"),false);
  assert.equal(formatTime(3723.045),"01:02:03,045");
  const a=normalizeChunks([{text:"Welcome",timestamp:[0,null]},{text:" to Wordstream",timestamp:[1.5,5]},{text:"ignored",timestamp:[7,8]}],4);
  assert.deepEqual(a,[{start:0,end:1.5,text:"Welcome"},{start:1.5,end:4,text:"to Wordstream"}]);
  assert.match(subtitles(a),/00:00:01,500 --> 00:00:04,000/);
  assert.equal(countWords("  A ṣéun.\n Ẹ káàárọ̀! "),4);
});
import {validCues,vttSubtitles,encodeWav} from "./dist/core.mjs";
test("validates manual cues; makes chronological VTT and mono 16 kHz WAV",()=>{
  const chunks=[{start:2,end:3,text:"later"},{start:0,end:1,text:"a < b"}];
  assert.equal(validCues(chunks),true);
  assert.equal(validCues([{start:0,end:0,text:"not valid"}]),false);
  assert.match(vttSubtitles(chunks),/^WEBVTT\n\n00:00:00.000 --> 00:00:01.000\na &lt; b/);
  const data=new DataView(encodeWav(Float32Array.from([0,1,-1])));
  assert.equal(data.getUint32(24,true),16000);
  assert.equal(data.getUint16(22,true),1);
  assert.equal(data.getInt16(46,true),32767);
  assert.equal(data.getInt16(48,true),-32768);
});
import {workspacePreferences,audioClock,WORKSPACE_DEFAULTS} from "./dist/core.mjs";
import {readFileSync} from "node:fs";
test("applies only supported workspace settings and never preserves unexpected fields",()=>{
  const raw={theme:"dark",speed:".75",skip:"10",cueDuration:"3",shortcuts:true,apiKey:"not-app-settings"};
  const clean=workspacePreferences(raw);
  assert.deepEqual(clean,{theme:"dark",speed:".75",skip:"10",cueDuration:"3",shortcuts:true});
  assert.deepEqual(workspacePreferences({theme:"automatic",speed:42,skip:"60",cueDuration:"-1",shortcuts:"1"}),WORKSPACE_DEFAULTS);
  assert.equal(audioClock(0),"0:00");
  assert.equal(audioClock(77.8),"1:17");
  assert.equal(audioClock(3601),"1:00:01");
});
test("keeps versioned shell references in sync and unique UI identifiers",()=>{
  const html=readFileSync(new URL("./dist/index.html",import.meta.url),"utf8");
  const js=readFileSync(new URL("./dist/app.js",import.meta.url),"utf8");
  const sw=readFileSync(new URL("./dist/sw.js",import.meta.url),"utf8");
  const ids=[...html.matchAll(/\sid="([^"]+)"/g)].map(m=>m[1]);
  assert.equal(new Set(ids).size,ids.length);
  for(const [,id] of js.matchAll(/\$\("([A-Za-z][\w-]*)"\)/g)) if (!id.startsWith("cue-")) assert.ok(ids.includes(id),"missing element "+id);
  for(const asset of ["./app.js?v=5","./style.css?v=4","./icon.svg?v=4"])assert.ok(html.includes(asset)&&sw.includes(asset));
  assert.ok(js.includes("./core.mjs?v=4")&&sw.includes("./core.mjs?v=4"));
});
