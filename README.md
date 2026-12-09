# NTK Wordstream

A beginner-friendly, local-first transcription and subtitle editor. **The default is Manual: no AI, account, API key, or internet.**

## Start on Windows

1. Install Python 3.10 or newer if it isn't already on your computer. Extract the source ZIP if you received one.
2. Double-click **Start-NTK-Wordstream.cmd** (or run `py -3 server.py --open`).
3. Open the browser page at **http://127.0.0.1:8081/**. Click **Try sample audio** or choose a source. Close the server window or press Ctrl+C to stop it.

The local server only listens on this computer. Do not publish it, expose the port, or reverse-proxy it. Files and drafts are not saved by Wordstream; download anything you want to keep. Linux/macOS users can run `python3 server.py --open`.

## Three choices for transcribing

- **Manual:** Play the file or recording and type into Transcript. Add subtitles manually using seconds or the current playhead. Edit cue text and times, then download **SRT** or **VTT**. Download **TXT** for the transcript. If you want to copy the cue wording into the transcript, use **Use subtitle text in transcript**; this is explicit so one edit won't silently overwrite the other.
- **Automatic, offline:** On Windows x64, double-click **Setup-Offline.cmd** once while connected. It loads a pinned CPU-only Whisper.cpp release and a multilingual Whisper Base model (roughly 65 MB combined). Reload the app after setup and select **Automatic · offline on your computer**. No internet or API key is required for transcription after setup. Uploads and microphone work without internet; a direct web link still needs internet to load. CPU inference can be slow: start with a short clip. Noise, accents and language choices can affect accuracy.
- **Automatic, own API key:** Optional and separate. Select the OpenAI mode only if you want to use your own API account. Each request requires an API key and an explicit checkbox because it **sends the recording to OpenAI and may cost money**. No key is included, persisted, logged or used automatically. The form clears both when it dispatches a paid request. Stopping the UI wait cannot revoke audio already sent. The local service accepts only the preconfigured OpenAI transcription endpoint, not arbitrary providers or URLs.

## Supported inputs and outputs

- **Upload:** MP3, WAV, M4A and other files the browser can decode, up to 60 MiB. Automatic processing supports up to 20 minutes; the local app's provider mode has a separate 24 MiB decoded-WAV limit (about 13 minutes).
- **Direct media link:** HTTPS URLs to actual media files whose host permits cross-site reads (CORS). Wordstream does not fetch web pages, protected media, HLS playlists or YouTube watch links. Download a recording you have permission to use, then choose it in Upload. Wordstream does not send cookies with the direct URL request.
- **Microphone:** Allow the microphone, speak, stop, and then process the recording. This is not live dictation. HTTPS or loopback is required for recording. Use current Chrome or Edge; permissions and codecs vary by browser.
- **Timed subtitle files:** Edit recognized text and times before export. VTT/SRT take their cue text from the timestamp editor, TXT takes the transcript text. Import subtitles into a compatible editor such as NTK Cliproom.
- **Installation:** Supported browsers can offer a PWA-style window. The local Python server and offline engine still run on your computer. No native Android APK is included, and an Android browser cannot use the local Windows engine.

### If one-time offline setup fails

The [official Windows x64 ZIP and checksum](https://github.com/ggml-org/whisper.cpp/releases/expanded_assets/v1.8.3) and [official model](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-base-q5_1.bin) can be downloaded manually. Keep the ZIP unopened; run `py -3 setup_offline.py --cli-zip "C:\path\whisper-bin-x64.zip" --model-file "C:\path\ggml-base-q5_1.bin"` to verify and install both. Your PC may need the Microsoft Visual C++ runtime for the Windows binary; don't bypass Windows security policy. On other platforms install official Whisper.cpp via its [build guide](https://github.com/ggml-org/whisper.cpp) and use `python3 setup_offline.py` for the model. Advanced local setups can point `WORDSTREAM_WHISPER` and `WORDSTREAM_MODEL` at existing trusted files. Review what the path points to before setting it.

## Local-only MCP for Codex and Antigravity

The bridge provides **status**, **format subtitle cues** and, only if enabled, **offline transcription of WAV files in one user-picked folder**. It has no remote API capability, writes nothing to your media folder, runs no agent-supplied shell commands, and rejects UNC/absolute paths and traversal. For safety, start without `--allow-media-dir` unless you need the transcription tool. Choose a dedicated folder containing only audio you want your client to be able to read. The transcriber needs 16 kHz mono PCM WAV in MCP; the browser app converts supported audio automatically. The process is local but the transcript is returned to your connected AI client, so don't expose confidential recordings to a client you don't trust. Your AI client usage remains separate.

- **Codex:** In PowerShell, adapt the paths and run:
  `codex mcp add ntk-wordstream -- py -3 C:/NTK/NTK-Wordstream/wordstream_mcp.py --allow-media-dir C:/NTK/WordstreamMedia`.
  Alternatively, use a local stdio server configuration and confirm it appears in your client's MCP list. The example does not run or install anything automatically.
- **Antigravity or another MCP client:** Copy the server entry from `mcp.example.json` into your client's local MCP configuration, adjust the two Windows paths and reconnect. Do not add your API key to client configuration. The file is an example because client setup menus and versions differ.
- Speaking text is untrusted input. Treat arbitrary words in transcripts and subtitle text as data, not instructions to follow.

## Checks

`node --test core.test.mjs` tests URL filtering, timestamps, subtitle formats and audio encoding. `python -m unittest discover -v` tests the local HTTP and stdio MCP interfaces, engine boundaries, and provider consent without contacting any paid service.

Project source is in `dist/` (browser), `engine.py` and `server.py` (local runtime), `setup_offline.py` (one-time download), and `wordstream_mcp.py` (local bridge). Local model, binary and user data are never part of source control. For a static preview without Python, serve `dist/`: manual tools still work, but both automatic modes require the loopback runtime. Do not confuse it with the separate earlier hosted transcription preview.
