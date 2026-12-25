import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Send, KeyRound, Radio } from "lucide-react";
import { AudioEngine } from "./audio/AudioEngine";
import { ControlBar } from "./components/ControlBar";
import { StatusOrb } from "./components/StatusOrb";
import { TranscriptFeed } from "./components/TranscriptFeed";
import { VoiceSocket } from "./services/VoiceSocket";
import {
  AssistantState,
  ErrorPayload,
  HealthResponse,
  LanguageMode,
  SessionInfo,
  TranscriptTurn,
} from "./types/voice";

const LANGUAGE_OPTIONS: { value: LanguageMode; label: string }[] = [
  { value: "auto", label: "Auto (تلقائي)" },
  { value: "masri", label: "مصري" },
  { value: "mixed", label: "Masri + English" },
  { value: "english", label: "English" },
];

export function App() {
  const [state, setState] = useState<AssistantState>("idle");
  const [isMuted, setIsMuted] = useState(false);
  const [language, setLanguage] = useState<LanguageMode>("auto");
  const [turns, setTurns] = useState<TranscriptTurn[]>([]);
  const [inputLevel, setInputLevel] = useState(0);
  const [outputLevel, setOutputLevel] = useState(0);
  const [error, setError] = useState<ErrorPayload | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sessionInfo, setSessionInfo] = useState<SessionInfo | null>(null);
  const [textDraft, setTextDraft] = useState("");

  const audioRef = useRef<AudioEngine | null>(null);
  const socketRef = useRef<VoiceSocket | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : null))
      .then((data: HealthResponse | null) => {
        if (data) setHealth(data);
      })
      .catch(() => {
        // Backend may still be booting
      });
  }, []);

  const upsertTurn = useCallback((incoming: TranscriptTurn) => {
    setTurns((prev) => {
      const idx = prev.findIndex((t) => t.id === incoming.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = incoming;
        return next;
      }
      return [...prev, incoming];
    });
  }, []);

  const stopConversation = useCallback(async () => {
    socketRef.current?.disconnect();
    socketRef.current = null;
    if (audioRef.current) {
      await audioRef.current.stop();
      audioRef.current = null;
    }
    setIsMuted(false);
    setState("idle");
    setSessionInfo(null);
  }, []);

  const startConversation = useCallback(async () => {
    setError(null);
    setState("connecting");

    const socket = new VoiceSocket({
      onState: (nextState) => setState(nextState),
      onTranscript: (turn) => upsertTurn(turn),
      onAudio: (pcmBuffer) => audioRef.current?.playPcmChunk(pcmBuffer),
      onInterrupt: () => audioRef.current?.flushPlayback(),
      onSessionInfo: (info) => setSessionInfo(info),
      onError: (err) => setError(err),
      onClose: async (unexpected) => {
        if (audioRef.current) {
          await audioRef.current.stop();
          audioRef.current = null;
        }
        setState(unexpected ? "error" : "idle");
        if (unexpected) {
          setError({
            code: "disconnected",
            message: "Lost connection to the EgyLang backend. Click Reconnect or Start again.",
            recoverable: true,
          });
        }
      },
    });

    const audio = new AudioEngine({
      onMicAudio: (pcmBuffer) => socket.sendAudio(pcmBuffer),
      onInputLevel: (lvl) => setInputLevel(lvl),
      onOutputLevel: (lvl) => setOutputLevel(lvl),
    });

    try {
      await audio.start();
      audioRef.current = audio;
      socketRef.current = socket;
      socket.connect(language);
    } catch (err) {
      await audio.stop();
      setState("error");
      setError({
        code: "mic_denied",
        message:
          err instanceof Error
            ? `Microphone access failed: ${err.message}`
            : "Microphone permission is required for voice conversations.",
        recoverable: false,
      });
    }
  }, [language, upsertTurn]);

  useEffect(() => {
    return () => {
      socketRef.current?.disconnect();
      void audioRef.current?.stop();
    };
  }, []);

  const handleToggleMute = useCallback(() => {
    setIsMuted((prev) => {
      const next = !prev;
      audioRef.current?.setMuted(next);
      socketRef.current?.sendMute(next);
      return next;
    });
  }, []);

  const handleLanguageChange = useCallback((mode: LanguageMode) => {
    setLanguage(mode);
    if (socketRef.current) {
      audioRef.current?.flushPlayback();
      socketRef.current.sendLanguage(mode);
    }
  }, []);

  const handleClear = useCallback(() => {
    setTurns([]);
    setError(null);
    audioRef.current?.flushPlayback();
    socketRef.current?.sendClear();
  }, []);

  const handleReconnect = useCallback(() => {
    setError(null);
    if (socketRef.current) {
      socketRef.current.sendReconnect();
    } else {
      void startConversation();
    }
  }, [startConversation]);

  const handleSendText = useCallback(
    (e: FormEvent) => {
      e.preventDefault();
      const trimmed = textDraft.trim();
      if (!trimmed || !socketRef.current) return;
      socketRef.current.sendText(trimmed);
      setTextDraft("");
    },
    [textDraft]
  );

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="brand">
          <div className="brand-badge">
            <Radio size={18} />
          </div>
          <div>
            <h1>
              EgyLang <span className="brand-ar">إيجي لانج</span>
            </h1>
            <p className="brand-sub">Real-Time Egyptian Arabic &amp; English Voice Agent</p>
          </div>
        </div>

        <div className="language-tabs" role="group" aria-label="Language style">
          {LANGUAGE_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              className={`lang-pill ${language === opt.value ? "active" : ""}`}
              onClick={() => handleLanguageChange(opt.value)}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </header>

      {health && !health.api_key_configured && (
        <div className="notice-banner notice-warning">
          <KeyRound size={18} />
          <div>
            <strong>Free API Key Needed:</strong> Add <code>GEMINI_API_KEY</code> to{" "}
            <code>egylang/.env</code> (free, no credit card required at{" "}
            <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">
              Google AI Studio
            </a>
            ) and restart the backend.
          </div>
        </div>
      )}

      {error && (
        <div className="notice-banner notice-error">
          <span>{error.message}</span>
        </div>
      )}

      <main className="main-stage">
        <StatusOrb
          state={state}
          isMuted={isMuted}
          inputLevel={inputLevel}
          outputLevel={outputLevel}
          onPrimaryClick={() => {
            if (state === "idle") void startConversation();
            else if (state === "listening" || state === "speaking") handleToggleMute();
          }}
        />

        <section className="transcript-panel">
          <div className="panel-header">
            <span>Live Conversation</span>
            {sessionInfo && (
              <span className="session-tag">
                {sessionInfo.provider} • {sessionInfo.language}
              </span>
            )}
          </div>
          <TranscriptFeed turns={turns} />

          {state !== "idle" && (
            <form className="text-fallback-form" onSubmit={handleSendText}>
              <input
                type="text"
                value={textDraft}
                onChange={(e) => setTextDraft(e.target.value)}
                placeholder="Optional: type in Masri or English..."
                dir="auto"
              />
              <button type="submit" disabled={!textDraft.trim()} aria-label="Send text">
                <Send size={16} />
              </button>
            </form>
          )}
        </section>
      </main>

      <footer className="bottom-bar">
        <ControlBar
          state={state}
          isMuted={isMuted}
          hasTranscript={turns.length > 0}
          onStart={() => void startConversation()}
          onStop={() => void stopConversation()}
          onToggleMute={handleToggleMute}
          onReconnect={handleReconnect}
          onClear={handleClear}
        />
      </footer>
    </div>
  );
}

export default App;
