import { useEffect, useRef } from "react";
import { TranscriptTurn } from "../types/voice";

interface TranscriptFeedProps {
  turns: TranscriptTurn[];
}

export function TranscriptFeed({ turns }: TranscriptFeedProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  if (turns.length === 0) {
    return (
      <div className="transcript-empty">
        <p className="empty-ar" dir="rtl">
          أهلاً بيك في إيجي لانج! اتكلم بالمصري أو بالإنجليزي أو الاتنين مع بعض.
        </p>
        <p className="empty-en">
          Real-time transcript will appear here as you speak. You can interrupt EgyLang anytime.
        </p>
      </div>
    );
  }

  return (
    <div className="transcript-feed" aria-live="polite">
      {turns.map((turn) => (
        <div
          key={turn.id}
          className={`turn-bubble turn-${turn.role} ${turn.is_final ? "turn-final" : "turn-streaming"}`}
        >
          <div className="turn-meta">
            <span className="turn-role">
              {turn.role === "user" ? "You" : turn.role === "assistant" ? "EgyLang" : "System"}
            </span>
            {!turn.is_final && <span className="turn-live-badge">live</span>}
          </div>
          <p className="turn-text" dir="auto">
            {turn.text}
          </p>
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  );
}
