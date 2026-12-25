import { Mic, MicOff, Loader2, Volume2, AlertTriangle, RefreshCw } from "lucide-react";
import { AssistantState } from "../types/voice";

interface StatusOrbProps {
  state: AssistantState;
  isMuted: boolean;
  inputLevel: number;
  outputLevel: number;
  onPrimaryClick: () => void;
}

const STATE_META: Record<
  AssistantState,
  { label: string; arabic: string; hint: string; ringClass: string }
> = {
  idle: {
    label: "Ready",
    arabic: "جاهز نبدأ",
    hint: "Tap the microphone to start a real-time conversation",
    ringClass: "orb-idle",
  },
  connecting: {
    label: "Connecting",
    arabic: "بنتصل...",
    hint: "Opening live audio stream",
    ringClass: "orb-thinking",
  },
  listening: {
    label: "Listening",
    arabic: "سامعك",
    hint: "Speak naturally in Masri, English, or both",
    ringClass: "orb-listening",
  },
  thinking: {
    label: "Thinking",
    arabic: "بفكر...",
    hint: "Processing your turn",
    ringClass: "orb-thinking",
  },
  speaking: {
    label: "Speaking",
    arabic: "بتكلم",
    hint: "Start talking anytime to interrupt",
    ringClass: "orb-speaking",
  },
  reconnecting: {
    label: "Reconnecting",
    arabic: "بنرجع الاتصال...",
    hint: "Restoring live session and context",
    ringClass: "orb-thinking",
  },
  error: {
    label: "Connection Issue",
    arabic: "في مشكلة في الاتصال",
    hint: "Check the notice below or try reconnecting",
    ringClass: "orb-error",
  },
};

export function StatusOrb({
  state,
  isMuted,
  inputLevel,
  outputLevel,
  onPrimaryClick,
}: StatusOrbProps) {
  const meta = STATE_META[state];
  const activeLevel = state === "speaking" ? outputLevel : isMuted ? 0 : inputLevel;
  const scale = 1 + activeLevel * 0.22;

  return (
    <div className="orb-section">
      <button
        type="button"
        className={`orb-button ${meta.ringClass} ${isMuted && state === "listening" ? "orb-muted" : ""}`}
        onClick={onPrimaryClick}
        aria-label={state === "idle" ? "Start conversation" : "Voice status indicator"}
        style={{ transform: `scale(${scale.toFixed(3)})` }}
      >
        <span className="orb-glow" />
        <span className="orb-core">
          {state === "connecting" || state === "thinking" ? (
            <Loader2 className="orb-icon spin" size={34} />
          ) : state === "reconnecting" ? (
            <RefreshCw className="orb-icon spin" size={32} />
          ) : state === "speaking" ? (
            <Volume2 className="orb-icon" size={34} />
          ) : state === "error" ? (
            <AlertTriangle className="orb-icon" size={32} />
          ) : isMuted && state !== "idle" ? (
            <MicOff className="orb-icon" size={34} />
          ) : (
            <Mic className="orb-icon" size={34} />
          )}
        </span>
      </button>

      <div className="status-labels">
        <div className="status-pill-row">
          <span className={`status-dot dot-${state}`} />
          <span className="status-en">{isMuted && state === "listening" ? "Muted" : meta.label}</span>
          <span className="status-sep">•</span>
          <span className="status-ar" dir="rtl">
            {isMuted && state === "listening" ? "الميكروفون مكتوم" : meta.arabic}
          </span>
        </div>
        <p className="status-hint">{meta.hint}</p>
      </div>
    </div>
  );
}
