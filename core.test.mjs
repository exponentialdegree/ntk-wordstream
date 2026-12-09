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
