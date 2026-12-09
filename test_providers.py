import base64
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import providers as p

SAMPLE=(Path(__file__).parent/"dist"/"sample.wav").read_bytes()
KEY="a-test-only-key-not-real"
WORDS="A caption."
FULL={"text":WORDS,"chunks":[{"timestamp":[.1,1.2],"text":WORDS}],"timing":"provider"}

class Adapters(TestCase):
    def run_case(self,option,reply,lang="auto"):
        with patch("providers.request",return_value=reply) as req:
            output=p.remote_transcribe(SAMPLE,KEY,lang,option)
            req.assert_called_once()
            return output,req.call_args.args

    def test_groq_models_use_documented_endpoint_and_segment_schemas(self):
        for key,model in (("groq-turbo","whisper-large-v3-turbo"),("groq-v3","whisper-large-v3")):
            with self.subTest(key=key):
                reply={"text":WORDS,"segments":[{"start":.1,"end":1.2,"text":WORDS}]}
                output,(host,path,method,body,headers)=self.run_case(key,reply,"en")
                self.assertEqual(output,FULL)
                self.assertEqual((host,path,method),("api.groq.com","/openai/v1/audio/transcriptions","POST"))
                self.assertEqual(headers["Authorization"],"Bearer "+KEY)
                for token in (b"verbose_json", b'timestamp_granularities[]',model.encode(),SAMPLE):
                    self.assertIn(token,body)

    def test_openrouter_distinguishes_free_exact_model_from_paid_and_missing_timings(self):
        answer,args=self.run_case("openrouter-fish",{"text":WORDS})
        self.assertEqual(answer,{"text":WORDS,"chunks":[],"timing":"none"})
        host,path,method,body,headers=args
        payload=json.loads(body)
        self.assertEqual((host,path,method),("openrouter.ai","/api/v1/audio/transcriptions","POST"))
        self.assertEqual(payload["model"],"fish-audio/transcribe-2-pro:free")
        self.assertEqual(base64.b64decode(payload["input_audio"]["data"]),SAMPLE)
        self.assertEqual(payload["response_format"],"json")
        self.assertNotIn("timestamp_granularities",payload)
        words=[{"word":"A","start":.1,"end":.3},{"word":"caption.","start":.4,"end":1.2}]
        answer,args=self.run_case("openrouter-whisper",{"text":WORDS,"words":words},"en")
        self.assertEqual(answer,FULL)
        self.assertEqual(json.loads(args[3])["model"],"openai/whisper-1")

    def test_gemini_dedicated_interactions_uses_documented_annotated_words(self):
        reply={"id":"interactions/example","status":"completed","steps":[
            {"type":"model_output","content":[{"type":"text","text":WORDS,"annotations":[
              {"type":"word_info","text":"A","start_offset":"0.100s","end_offset":"0.300s"},
              {"type":"word_info","text":"caption.","start_offset":"0.400s","end_offset":"1.200s"}]}]}]}
        answer,(host,path,method,body,headers)=self.run_case("gemini-transcribe",reply,"ha")
        payload=json.loads(body)
        self.assertEqual(answer,FULL)
        self.assertEqual((host,path,method),("generativelanguage.googleapis.com","/v1beta/interactions","POST"))
        self.assertEqual(headers["x-goog-api-key"],KEY)
        self.assertEqual(payload["model"],"gemini-3.5-transcribe")
        self.assertEqual(payload["generation_config"]["transcription_config"],{"mode":{"type":"verbatim","timestamp_granularities":["word"]},"language_codes":["ha-NG"]})
        self.assertFalse(payload["store"])
        self.assertEqual(base64.b64decode(payload["input"][0]["data"]),SAMPLE)

    def test_deepgram_nova3_raw_wav_and_utterances(self):
        reply={"results":{"channels":[{"alternatives":[{"transcript":WORDS}]}],"utterances":[{"start":.1,"end":1.2,"transcript":WORDS}]}}
        answer,(host,path,method,body,headers)=self.run_case("deepgram-nova3",reply)
        self.assertEqual(answer,FULL)
        self.assertEqual(host,"api.deepgram.com");self.assertEqual(method,"POST")
        self.assertIn("/v1/listen?",path);self.assertIn("language=multi",path);self.assertIn("utterances=true",path)
        self.assertEqual(body,SAMPLE);self.assertEqual(headers["Authorization"],"Token "+KEY)

    def test_assemblyai_workflow_raw_upload_fixed_model_poll_and_milliseconds(self):
        url="https://cdn.assemblyai.com/upload/file-123"
        sequence=[{"upload_url":url},{"id":"job_456","status":"queued"},
                  {"id":"job_456","status":"processing"},{"id":"job_456","status":"completed","text":WORDS,
                    "words":[{"text":"A","start":100,"end":300},{"text":"caption.","start":400,"end":1200}]}]
        with patch("providers.request",side_effect=sequence) as req,patch("providers.time.sleep"):
            self.assertEqual(p.remote_transcribe(SAMPLE,KEY,"auto","assemblyai-u2"),FULL)
            self.assertEqual([(a.args[0],a.args[1],a.args[2]) for a in req.call_args_list],[
              ("api.assemblyai.com","/v2/upload","POST"),("api.assemblyai.com","/v2/transcript","POST"),
              ("api.assemblyai.com","/v2/transcript/job_456","GET"),("api.assemblyai.com","/v2/transcript/job_456","GET")])
            self.assertEqual(req.call_args_list[0].args[3],SAMPLE)
            self.assertEqual(json.loads(req.call_args_list[1].args[3]),{"audio_url":url,"speech_models":["universal-2"],"language_detection":True})
            self.assertEqual(req.call_args_list[1].args[4]["Authorization"],KEY)

    def test_no_fallback_or_call_after_bad_selection_or_provider_denial(self):
        with patch("providers.request",side_effect=p.WordstreamError("quota fixture")) as req:
            with self.assertRaises(p.WordstreamError):p.remote_transcribe(SAMPLE,KEY,"auto","unknown-model")
            with self.assertRaises(p.WordstreamError):p.remote_transcribe(SAMPLE,KEY,"yo","gemini-transcribe")
            with self.assertRaises(p.WordstreamError):p.remote_transcribe(SAMPLE,"invalid","auto","gemini-transcribe")
            req.assert_not_called()
            with self.assertRaisesRegex(p.WordstreamError,"quota fixture"):p.remote_transcribe(SAMPLE,KEY,"auto","groq-turbo")
            req.assert_called_once()
        with patch("providers.request",return_value={"upload_url":"https://example.org/upload/file"}) as req:
            with self.assertRaisesRegex(p.WordstreamError,"upload address"):
                p.remote_transcribe(SAMPLE,KEY,"auto","assemblyai-u2")
            req.assert_called_once()

    def test_https_429_is_safe_and_not_retried(self):
        with patch("providers.http.client.HTTPSConnection") as connect:
            req=connect.return_value
            req.getresponse.return_value.status=429
            with self.assertRaisesRegex(p.WordstreamError,"rate limit"):
                p.request("api.groq.com","/openai/v1/audio/transcriptions","POST",b"fixture",{})
            req.request.assert_called_once()
            req.getresponse.return_value.read.assert_not_called()
