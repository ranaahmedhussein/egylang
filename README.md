# EgyLang (إيجي لانج) — Real-Time Egyptian Arabic Voice Agent

EgyLang is a low-latency, real-time conversational voice assistant designed for **Egyptian Arabic (عامية مصرية)**, **English**, and **natural Arabic–English code-switching** (*e.g., "عندنا meeting بكرة الصبح، ممكن نراجع الـ slides؟"*).

It runs **100% on a $0 free tier with no credit card required**, using the **Google Gemini Live API** (`BidiGenerateContent` WebSocket) behind a clean, modular FastAPI + React/TypeScript + Web Audio `AudioWorklet` stack.

---

## Key Features

- **True Real-Time Speech-to-Speech**: Continuous microphone streaming (`16 kHz` PCM16) and live speaker playback (`24 kHz` PCM16) via `AudioWorklet` — no record-and-upload delays.
- **Natural Barge-In & Interruption**: Speak anytime while EgyLang is talking; server-side VAD triggers immediate playback buffer flushing.
- **3-Way Language Adaptation**: Automatically mirrors **Egyptian Arabic (Masri)**, **Cairo Arabic–English code-switching**, or **English**, avoiding stiff Modern Standard Arabic (الفصحى) unless asked.
- **Live Bilingual Transcripts**: Real-time streaming input and output transcriptions with automatic RTL/LTR layout (`dir="auto"`).
- **Resilient Session Handling**: Automatic WebSocket reconnection with conversation context restoration and mute/end-call/clear controls.
- **Modular & Extensible**: Abstract `VoiceProvider` contract (`backend/app/providers/base.py`) allows future plug-ins like `VoiceTut-TTS` + `QwenCleo-ASR` without touching the frontend.

---

## Architecture Overview

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the complete hardware audit, technology evaluation matrix, and design rationale.

```text
egylang/
├── ARCHITECTURE.md                  # Research, hardware check & architecture decision
├── README.md                        # Setup, usage, limitations & testing
├── .env.example                     # Safe template (never commit .env)
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── config.py                # Pydantic settings (.env loader)
│   │   ├── language.py              # Egyptian Arabic + code-switching system prompts
│   │   ├── session.py               # Conversation state & transcript history
│   │   ├── main.py                  # FastAPI server (/api/health & /ws/voice)
│   │   └── providers/
│   │       ├── base.py              # Abstract VoiceProvider & VoiceSession interfaces
│   │       └── gemini_live.py       # Google Gemini Live API bidirectional client
│   └── tests/
│       └── test_egylang_backend.py  # Unit & WebSocket integration tests
└── frontend/
    ├── public/audio/
    │   ├── mic-processor.js         # AudioWorklet: hardware rate -> 16 kHz PCM16
    │   └── player-processor.js      # AudioWorklet: 24 kHz PCM16 ring buffer + barge-in flush
    └── src/
        ├── audio/AudioEngine.ts     # Web Audio lifecycle, echo cancellation, mute
        ├── services/VoiceSocket.ts  # WebSocket client + auto-reconnect
        └── components/              # StatusOrb, TranscriptFeed, ControlBar
```

---

## Prerequisites

- **Python 3.11+** (verified on Python 3.13.5)
- **Node.js 20+** and **npm** (verified on Node v24.18.1)
- A modern browser (**Chrome** or **Edge** recommended) with microphone access
- A **free Google AI Studio API Key** (no credit card required)

---

## Setup Instructions

### 1. Get a Free Gemini API Key
1. Visit [Google AI Studio API Keys](https://aistudio.google.com/apikey) and sign in with a Google account.
2. Click **Create API key** (Free tier — **$0**, no billing or credit card required).

### 2. Configure Environment Variables
Copy `.env.example` to `.env` inside `egylang/`:

```powershell
cd egylang
Copy-Item .env.example .env
```

Edit `egylang/.env` and set your key:

```env
GEMINI_API_KEY=your_google_ai_studio_key_here
GEMINI_LIVE_MODEL=gemini-2.5-flash-native-audio-preview-12-2025
GEMINI_VOICE_NAME=Aoede
```

> **Security Note:** `.env` is listed in `.gitignore`. API keys are loaded strictly on the FastAPI backend and are never exposed to the browser.

### 3. Install Backend Dependencies

```powershell
cd egylang\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(If you already have the packages installed globally in Python, you can run `uvicorn` directly without activating a separate venv.)*

### 4. Install Frontend Dependencies

```powershell
cd egylang\frontend
npm install
```

---

## Running EgyLang

Start the backend and frontend in two separate terminals:

**Terminal 1 — FastAPI Backend:**
```powershell
cd egylang\backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — React + Vite Frontend:**
```powershell
cd egylang\frontend
npm run dev
```

Open **`http://localhost:5173`** in Chrome/Edge, allow microphone permission, and click **Start Conversation**.

---

## Testing Instructions

### Automated Backend Tests (No API Key Required)
Runs unit tests for secret safety, Egyptian Arabic prompt rules, session transcript merging, and full WebSocket audio/interrupt/text/reconnect flows using a deterministic mock provider:

```powershell
cd egylang\backend
python -m pytest tests/test_egylang_backend.py -v
```

### Frontend Type-Check & Production Build

```powershell
cd egylang\frontend
npm run build
```

### Manual End-to-End Egyptian Arabic Conversation Checklist
With a valid `GEMINI_API_KEY` in `.env`:
1. **Pure Egyptian Arabic**: Say *"إزيك يا إيجي لانج، ممكن تقولي أعمل إيه عشان أذاكر للانترفيو؟"* → Confirm response is in natural Cairene Masri, not formal MSA.
2. **Arabic–English Code-Switching**: Say *"عندي presentation مهمة بكرة وعايز أظبط الـ slides"* → Confirm natural bilingual mirroring.
3. **English & Mid-Call Switch**: Speak in English, then switch back to Egyptian Arabic mid-session.
4. **Barge-In / Interruption**: While EgyLang is speaking, start talking → Confirm audio playback stops immediately and the orb returns to **Listening**.
5. **Mute & End Call**: Click **Mute** (mic stops streaming) and **End Call** (cleanly closes microphone & WebSocket).

---

## Model & API Reference

- **Provider**: Google Gemini Live API (`v1beta` `BidiGenerateContent` via `google-genai` SDK `client.aio.live.connect`)
- **Model**: `gemini-2.5-flash-native-audio-preview-12-2025` (configurable via `GEMINI_LIVE_MODEL`)
- **Audio Format**:
  - Upstream Mic: `audio/pcm;rate=16000` (mono, little-endian 16-bit PCM)
  - Downstream Playback: `24000 Hz` (mono, little-endian 16-bit PCM)
- **Transcriptions**: `input_audio_transcription` and `output_audio_transcription` enabled in `LiveConnectConfig`

---

## Known Free-Tier Limitations & Future Upgrades

1. **Free-Tier Quotas**: Google AI Studio Free Tier limits concurrent Live WebSocket sessions (~3 concurrent) and enforces RPM/TPM caps. Rapidly opening/closing connections can trigger `429` or `1008` quota errors.
2. **Session Duration**: Continuous Live API connections cap around 10–15 minutes; use **Reconnect** (or automatic reconnect) to resume with restored context.
3. **Free-Tier Data Usage**: Under Google AI Studio's free tier, audio/text inputs may be used by Google to improve products. Upgrading to a paid tier disables training on user data.
4. **OpenAI Realtime API**: Not enabled by default (OpenAI provides no free tier; tested user-supplied key returned `401 invalid_api_key`).
5. **Future Modular Upgrades (`VoiceProvider`)**:
   - **VoiceTut-TTS + QwenCleo-ASR**: For 100% local/offline Egyptian Arabic speech with zero cloud dependency once CUDA PyTorch / dedicated GPU (>4 GB VRAM) or `audio.cpp` GGUF serving is configured.
   - **Custom voices, persistent memory, and tool calling** can be added inside `backend/app/providers/` without changing the frontend.
