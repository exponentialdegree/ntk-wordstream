# NTK Wordstream: choosing a transcription provider

**Start with Groq (G-R-O-Q, not Grok).** Try a short recording with Whisper Large v3 Turbo. Compare the same recording with Gemini or with Whisper Large v3 if names or phrasing need a second pass. No online key is required for Manual or Automatic Offline.

| Provider | Free access | Where to start |
| --- | --- | --- |
| Groq | Free tier with request and audio limits. Large v3 Turbo and Large v3 are documented transcription models. | [Create a Groq key](https://console.groq.com/keys) · [Speech-to-text docs](https://console.groq.com/docs/speech-to-text) · [Limits](https://console.groq.com/docs/rate-limits) |
| Gemini | Google lists a free tier for Gemini 3.5 Transcribe on eligible projects, and [lists Nigeria as supported](https://aistudio.google.com/docs/available-regions). Google says free-tier inputs can be used to improve its products; use offline mode for private recordings. | [Create a Gemini key](https://aistudio.google.com/apikey) · [Transcription docs](https://aistudio.google.com/docs/transcribe) · [Pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-transcribe) |
| OpenRouter | Fish Audio Transcribe 2 Pro's exact `:free` model was listed at zero price on December 9, 2026. Availability can change. Other models can cost money even with the same key. | [Create an OpenRouter key](https://openrouter.ai/settings/keys) · [Free model listing](https://openrouter.ai/fish-audio/transcribe-2-pro%3Afree) · [Speech-to-text docs](https://openrouter.ai/docs/guides/overview/multimodal/stt) |
| Deepgram | Starter credit for new accounts, not a recurring free tier. | [Starter-credit and pricing details](https://deepgram.com/pricing) · [Create a key](https://console.deepgram.com/) |
| AssemblyAI | Starter credit for new accounts, not a recurring free tier. | [Trial details](https://support.assemblyai.com/articles/5370767329-can-i-sign-up-for-free) · [Create a key](https://www.assemblyai.com/dashboard/) |

## Use a key safely

1. Open NTK Wordstream using the Windows launcher. In **Automatic online**, choose your provider and model.
2. Paste its key into the app, not ChatGPT or a GitHub issue. Wordstream does not save your key or include it in an export.
3. Use a short, non-sensitive sample first. Only accept the upload notice if you want that provider to receive the audio. If you want to avoid charges, use a project with billing disabled or a provider-side spending limit where one is available. Wordstream cannot see your balance or enforce a provider's quota.
4. Check the wording and subtitle timing before exporting. If an engine supplies text without timing, you can edit or add timestamps manually.

A free API tier is separate from a free web app or a paid chat subscription. No provider account, key, credits, or quota comes bundled with Wordstream. The app sends requests only to the provider you select; it does not silently switch to another provider or paid model.
