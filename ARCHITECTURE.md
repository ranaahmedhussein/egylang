# EgyLang — Technology Research & Architecture Decision

## 1. Environment & Hardware Audit (Phase 1)

| Component | Detected Environment | Impact on Design |
| :--- | :--- | :--- |
| **OS** | Windows 11 (`10.0.26300`) | Native local dev; browser Web Audio API works directly in Chrome/Edge. |
| **CPU & RAM** | 12-core AMD64 CPU, 15.21 GB RAM | Enough for lightweight client/server orchestration, tight for simultaneous local Whisper + LLM + TTS. |
| **GPU / PyTorch** | NVIDIA RTX 2050 (4 GB VRAM); `torch 2.9.1+cpu` (CUDA disabled) | 4 GB VRAM + CPU-only PyTorch cannot sustain <1s real-time local LLM + VoiceTut-TTS simultaneously without heavy quantization/CUDA setup. |
| **System Tools** | Python 3.13.5, Node v24.18.1, npm 11.16.0; no `ffmpeg`, no `ollama`, no `git` | Avoid dependencies requiring `ffmpeg` or `ollama` in the MVP; stream raw PCM (`audio/pcm`) directly over WebSockets. |
| **Existing Credentials** | OpenAI key tested → **HTTP 401 (`invalid_api_key`)**. No `GEMINI_API_KEY` or `GROQ_API_KEY` in environment. | OpenAI Realtime API cannot be used (invalid key + no free tier). Requires a genuinely $0, no-credit-card API or local option. |

---

## 2. Technology Evaluation Matrix

### A. Real-Time Speech-to-Speech (Native)

| Candidate | Free? | Credit Card? | Rate / Usage Limits | API Key? | Local GPU? | Egyptian Arabic (`ar-EG`) | Real-Time Streaming & Barge-In | Limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Google Gemini Live API** (`gemini-2.5-flash-native-audio-preview-12-2025`) | **Yes ($0 Free Tier)** | **No** (via Google AI Studio) | ~3 concurrent WS sessions; ~10–15 min max session; tighter preview RPM/TPM caps | Yes (`GEMINI_API_KEY`) | No | **Native** (`ar-EG` + English code-switching directly from audio) | **Yes** (Bidirectional WebSocket `BidiGenerateContent`, server VAD, instant `interrupted` barge-in) | Free-tier inputs may be used by Google to improve products; preview model IDs evolve; can hit `1008`/`429` under heavy quota load; occasional MSA dialect drift without strong system instructions. |
| **OpenAI Realtime API** (`gpt-4o-realtime`) | **No** | Yes (Pay-as-you-go) | Prepaid credits required | Yes | No | Good | Yes | Tested provided key returned `401 invalid_api_key`; ChatGPT Plus does not include API credits. |

### B. Speech-to-Text (STT) — Modular Alternatives

| Candidate | Free? | Credit Card? | Limits | API Key? | Local GPU? | Egyptian Arabic | Streaming? | Limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Groq `whisper-large-v3-turbo`** | Yes (Free Plan) | No | ~20 RPM, 7,200 audio sec/hr, 25 MB max | Yes (`GROQ_API_KEY`) | No | Good, though sometimes writes English loanwords in Arabic script | Chunk-based (not true continuous streaming) | Adds turn-taking latency vs. native audio; rate-limited on free tier. |
| **Faster-Whisper** (`small`/`medium`) | Yes (Open Source) | No | Unlimited | No | Optional (`int8` on CPU works) | Fair (weak on heavy Egyptian slang & code-switching vs fine-tunes) | Pseudo-streaming via VAD chunks | Higher WER on colloquial Masri; slower on CPU (`medium` lags on 12-core CPU). |
| **QwenCleo-ASR (1.7B)** | Yes (Open Source) | No | Unlimited | No | Recommended (1.7B model) | **Best open-source Egyptian WER (~19.85%)** | Yes (`asr.stream()`) | Heavy for CPU-only PyTorch / 4 GB VRAM alongside LLM + TTS. |

### C. Language Models (LLM) — Modular Alternatives

| Candidate | Free? | Credit Card? | Limits | API Key? | Local GPU? | Egyptian Arabic | Streaming? | Limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Gemini API Free Tier** (`gemini-2.5-flash`) | Yes | No | Free-tier RPM/TPM/RPD caps | Yes (`GEMINI_API_KEY`) | No | Strong Masri + code-switching | Yes | Free-tier data logging; rate limits. |
| **Groq Free Tier** (`qwen/qwen3-32b`, `openai/gpt-oss-20b`) | Yes | No | Free-tier RPM/TPM/RPD | Yes (`GROQ_API_KEY`) | No | Good (Qwen3), weaker than Gemini on deep Egyptian idioms | Very fast token streaming | Note: Meta Llama models moved out of Groq self-serve free tier. |
| **Local Ollama** (`qwen2.5:3b` / `gemma3:4b`) | Yes | No | Unlimited | No | Fits 4 GB VRAM if CUDA installed | Weak–Moderate (small 3B–4B models slip into MSA) | Yes | `ollama` not installed; 4 GB VRAM limits model intelligence. |

### D. Text-to-Speech (TTS) — Modular Alternatives

| Candidate | Free? | Credit Card? | Limits | API Key? | Local GPU? | Egyptian Arabic | Streaming? | Limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **VoiceTut-TTS** (`mohammedaly22/VoiceTut-TTS`) | Yes (Open Source) | No | Unlimited | No | ~2.93 GB VRAM (fp16) or ~2.5 GB RAM (`VoiceTut-TTS-GGUF` via `audio.cpp`) | **Best open-source Masri + code-switching** (trained on 380h Egyptian podcasts) | Sentence/chunk streaming | TTFA ~1.68s and RTF ~1.13× on T4 GPU; too slow on CPU-only setup for sub-second barge-in MVP. Ideal future upgrade! |
| **Edge-TTS** (`ar-EG-SalmaNeural`, `ar-EG-ShakirNeural`) | Yes | No | Unofficial endpoint rate limits | No | No | Very natural Egyptian pronunciation | Streams MP3 chunks (~300–500ms TTFA) | Unofficial Microsoft Edge Read-Aloud protocol; slight accent shift on inline English words; requires `ffmpeg` or browser decoding. |

---

## 3. Chosen MVP Architecture: Option A — Native Real-Time Speech-to-Speech (Gemini Live API)

We selected **Option A (Native Speech-to-Speech via Google Gemini Live API)** behind a **modular backend provider interface** (`VoiceProvider`).

### Why Option A is the Best Fit for EgyLang
1. **Genuinely $0 & Zero Credit Card**: Uses the Google AI Studio Free Tier (`GEMINI_API_KEY`).
2. **True Real-Time Conversational Feel**: Bidirectional audio streaming over WebSockets (`16 kHz` PCM in → `24 kHz` PCM out) with ~300–700ms latency—no record-upload-wait lag.
3. **Superior Egyptian Arabic + Code-Switching**: Because audio is processed natively end-to-end, English words inside Egyptian sentences (*"عندنا meeting بكرة الصبح"*) are understood and spoken smoothly without ASR script-mangling.
4. **Built-in VAD & Instant Barge-In**: Server-side `AutomaticActivityDetection` emits `interrupted` signals the moment the user speaks over the assistant, allowing the browser `AudioWorklet` to flush playback instantaneously.
5. **Simplest, Cleanest MVP**: Eliminates chaining 3 separate models and avoids overloading a 4 GB VRAM / CPU-only PyTorch machine.
6. **Extensible Modular Design**: Because `backend/app/providers/base.py` defines an abstract `VoiceProvider` contract, you can later plug in a **Modular Option B** (`QwenCleo-ASR` / `Groq Whisper` + `LLM` + `VoiceTut-TTS` / `Edge-TTS`) without rewriting the React frontend or WebSocket protocol.

### System Data Flow

```text
[Browser Mic (16 kHz)]
   │  AudioWorklet (Capture + Local Mic Level / Mute)
   ▼
[React + TypeScript Client] ◄═══ WebSocket (PCM binary / JSON control & transcripts) ═══► [FastAPI Backend]
   │                                                                                            │
   ▼  AudioWorklet Ring-Buffer Playback (24 kHz PCM)                                            │ (API key stays server-side)
[Instant Barge-In Flush on `interrupted`]                                                       ▼
                                                                                     [Gemini Live API]
                                                                               (`BidiGenerateContent` v1beta)
                                                                               - Native Audio + ar-EG System Prompt
                                                                               - Input & Output Transcriptions
```

---

## 4. Known Free-Tier Limitations & Future Paid/Local Upgrades
- **Session Duration**: Gemini Live sessions cap around 10–15 minutes of continuous audio; the backend and frontend support clean session restart/reconnect.
- **Concurrency & Quotas**: Free tier allows ~3 concurrent WebSocket sessions and enforces RPM/TPM/RPD caps (`1008` or `429` if exceeded).
- **Privacy**: Google AI Studio Free Tier data may be used by Google to improve products (upgrading to a paid tier disables training).
- **Future Swappable Upgrade**: Adding `VoiceTut-TTS` (via CUDA PyTorch or `audio.cpp` GGUF) + `QwenCleo-ASR` behind `VoiceProvider` would enable 100% offline, private Egyptian voice conversations once CUDA/GPU resources are configured.
