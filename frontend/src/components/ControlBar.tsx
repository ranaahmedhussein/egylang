import { Mic, MicOff, Phone, PhoneOff, RefreshCw, Trash2 } from "lucide-react";
import { AssistantState } from "../types/voice";

interface ControlBarProps {
  state: AssistantState;
  isMuted: boolean;
  hasTranscript: boolean;
  onStart: () => void;
  onStop: () => void;
  onToggleMute: () => void;
  onReconnect: () => void;
  onClear: () => void;
}

export function ControlBar({
  state,
  isMuted,
  hasTranscript,
  onStart,
  onStop,
  onToggleMute,
  onReconnect,
  onClear,
}: ControlBarProps) {
  const isActive = state !== "idle";

  return (
    <div className="control-bar">
      {!isActive ? (
        <button type="button" className="btn btn-primary" onClick={onStart}>
          <Phone size={18} />
          <span>Start Conversation</span>
        </button>
      ) : (
        <>
          <button
            type="button"
            className={`btn ${isMuted ? "btn-warning" : "btn-secondary"}`}
            onClick={onToggleMute}
            title={isMuted ? "Unmute microphone" : "Mute microphone"}
          >
            {isMuted ? <MicOff size={18} /> : <Mic size={18} />}
            <span>{isMuted ? "Unmute" : "Mute"}</span>
          </button>

          {state === "error" && (
            <button type="button" className="btn btn-secondary" onClick={onReconnect}>
              <RefreshCw size={18} />
              <span>Reconnect</span>
            </button>
          )}

          <button type="button" className="btn btn-danger" onClick={onStop}>
            <PhoneOff size={18} />
            <span>End Call</span>
          </button>
        </>
      )}

      {hasTranscript && (
        <button
          type="button"
          className="btn btn-ghost"
          onClick={onClear}
          title="Clear conversation history"
        >
          <Trash2 size={17} />
          <span>Clear</span>
        </button>
      )}
    </div>
  );
}
