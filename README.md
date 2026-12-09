# NTK Wordstream

A beginner-friendly, local-first transcription and subtitle editor. **The default is Manual: no AI, account, API key, or internet.**

## Windows desktop installer

See [Windows desktop and installation](WINDOWS.md) for the Tauri installer, verification, and GitHub build instructions. The source-based launch below remains available.

## Start the browser build from source on Windows

1. Install Python 3.10 or newer if it isn't already on your computer. Extract the source ZIP if you received one.
2. Double-click **Start-NTK-Wordstream.cmd** (or run `py -3 server.py --open`).
3. Open the browser page at **http://127.0.0.1:8081/**. Click **Try sample audio** or choose a source. Close the server window or press Ctrl+C to stop it.

The local server only listens on this computer. Do not publish it, expose the port, or reverse-proxy it. Files and drafts are not saved by Wordstream; download anything you want to keep. Linux/macOS users can run `python3 server.py --open`.

## Workspace settings

Use **Settings** to choose an appearance (dark, light, or system), playback speed, skip interval, default subtitle duration, and optional playback keyboard shortcuts. These settings are kept only in this browser. They don't save recordings, draft text, API keys, or which provider you chose. Return to **Quick guide** at any time without changing your work.

The audio controls support play/pause, seeking, and jumping backwards/forwards by the interval you set. The playback speed only changes what you hear while editing. It doesn't affect the recording sent to a transcription engine or subtitle timing. When enabled, **Space** toggles playback and the **left/right arrow** keys jump, unless focus is in an editor, field, dialog, or another control.

## Three choices for transcribing

- **Manual:** Play the file or recording and type into Transcript. Add subtitles manually using seconds or the current playhead. Edit cue text and times, then download **SRT** or **VTT**. Download **TXT** for the transcript. If you want to copy the cue wording into the transcript, use **Use subtitle text in transcript**; this is explicit so one edit won't silently overwrite the other.
- **Automatic, offline:** On Windows x64, double-click **Setup-Offline.cmd** once while connected. It loads a pinned CPU-only Whisper.cpp release and a multilingual Whisper Base model (roughly 65 MB combined). Reload the app after setup and select **Automatic · offline on your computer**. No internet or API key is required for transcription after setup. Uploads and microphone work without internet; a direct web link still needs internet to load. CPU inference can be slow: start with a short clip. Noise, accents and language choices can affect accuracy.
- **Automatic, own API key:** Choose a provider and a listed speech model, then paste the API key for that provider. Groq Whisper Large V3 Turbo is the first online option. OpenRouter defaults to the listed Fish Audio free model when selected, and never switches to paid Whisper for you. See the [provider guide](PROVIDERS.md) for free quotas, starter credits, paid choices, and key links. Manual and offline modes need no key.
- For each online send, tick the box confirming that **your recording goes to the selected provider and charges may apply**. Free eligibility and billing are set by your provider account; Wordstream cannot check your balance, enable billing, or guarantee an online request is free. The form clears the key and consent when dispatching, when changing provider or model, or when leaving provider mode. Keys are never persisted or logged. Stopping the local wait cannot revoke audio already sent. The server accepts only the built-in provider/model choices; no fallback to another provider or model is attempted by Wordstream. OpenRouter handles its own upstream routing.
- Provider-measured timestamps become editable subtitles whenever returned. The OpenRouter Fish option intentionally asks for plain text; use manual cues for timings. Wordstream never invents timings. A model or provider may mishear names or accents. Check language settings, listen back, and correct the text and timings before sharing. AssemblyAI processes an online job that can outlast the app's wait; Google Gemini's free tier can use submitted data to improve products. Review provider data handling before uploading confidential recordings.

## Supported inputs and outputs

- **Upload:** MP3, WAV, M4A and other files the browser can decode, up to 60 MiB. Automatic processing supports up to 20 minutes; the selected online model shows its decoded WAV cap (13 or 24 MiB, about 7 or 13 minutes).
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

`node --test core.test.mjs` tests URL filtering, timestamps, subtitle formats and audio encoding. `python -m unittest discover -v` tests the local HTTP and stdio MCP interfaces, engine boundaries, model allowlists, and provider consent without sending audio to an online service. Provider contracts are exercised using mocked provider responses, not live API keys.

Project source is in `dist/` (browser), `engine.py` and `server.py` (local runtime), `providers.py` (fixed opt-in API adapters), `setup_offline.py` (one-time download), and `wordstream_mcp.py` (local bridge). Local model, binary and user data are never part of source control. For a static preview without Python, serve `dist/`: manual tools still work, but both automatic modes require the loopback runtime. Do not confuse it with the separate earlier hosted transcription preview.
