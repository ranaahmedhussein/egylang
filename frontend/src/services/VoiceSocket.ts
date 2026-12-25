import {
  AssistantState,
  ErrorPayload,
  LanguageMode,
  SessionInfo,
  TranscriptTurn,
} from "../types/voice";

export interface VoiceSocketHandlers {
  onState: (state: AssistantState) => void;
  onTranscript: (turn: TranscriptTurn) => void;
  onAudio: (pcmBuffer: ArrayBuffer) => void;
  onInterrupt: () => void;
  onSessionInfo: (info: SessionInfo) => void;
  onError: (err: ErrorPayload) => void;
  onClose: (unexpected: boolean) => void;
}

export class VoiceSocket {
  private ws: WebSocket | null = null;
  private handlers: VoiceSocketHandlers;
  private manualClose = false;
  private retryCount = 0;
  private maxRetries = 3;
  private retryTimer: number | null = null;
  private pingTimer: number | null = null;
  private language: LanguageMode = "auto";

  constructor(handlers: VoiceSocketHandlers) {
    this.handlers = handlers;
  }

  connect(language: LanguageMode): void {
    this.language = language;
    this.manualClose = false;
    this.retryCount = 0;
    this.openSocket();
  }

  private openSocket(): void {
    this.clearTimers();
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${window.location.host}/ws/voice?language=${encodeURIComponent(this.language)}`;

    const ws = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;

    ws.onopen = () => {
      this.retryCount = 0;
      this.pingTimer = window.setInterval(() => {
        this.sendJson({ type: "ping" });
      }, 25000);
    };

    ws.onmessage = (event) => {
      if (event.data instanceof ArrayBuffer) {
        this.handlers.onAudio(event.data);
        return;
      }
      if (typeof event.data !== "string") return;

      try {
        const msg = JSON.parse(event.data);
        switch (msg.type) {
          case "state":
            this.handlers.onState(msg.state as AssistantState);
            break;
          case "transcript":
            if (msg.turn) this.handlers.onTranscript(msg.turn as TranscriptTurn);
            break;
          case "interrupt":
            this.handlers.onInterrupt();
            break;
          case "session_info":
            this.handlers.onSessionInfo(msg as SessionInfo);
            break;
          case "error":
            this.handlers.onError({
              code: msg.code || "error",
              message: msg.message || "Unknown voice error",
              recoverable: Boolean(msg.recoverable),
            });
            break;
          default:
            break;
        }
      } catch {
        // Ignore malformed non-JSON frame
      }
    };

    ws.onclose = () => {
      this.clearTimers();
      this.ws = null;
      if (this.manualClose) {
        this.handlers.onClose(false);
        return;
      }

      if (this.retryCount < this.maxRetries) {
        this.retryCount++;
        this.handlers.onState("reconnecting");
        const delayMs = 1000 * Math.pow(2, this.retryCount - 1);
        this.retryTimer = window.setTimeout(() => this.openSocket(), delayMs);
      } else {
        this.handlers.onClose(true);
      }
    };
  }

  sendAudio(pcmBuffer: ArrayBuffer): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(pcmBuffer);
    }
  }

  sendMute(muted: boolean): void {
    this.sendJson({ type: "mute", muted });
  }

  sendLanguage(mode: LanguageMode): void {
    this.language = mode;
    this.sendJson({ type: "language", mode });
  }

  sendText(text: string): void {
    this.sendJson({ type: "text", text });
  }

  sendReconnect(): void {
    this.sendJson({ type: "reconnect" });
  }

  sendClear(): void {
    this.sendJson({ type: "clear" });
  }

  disconnect(): void {
    this.manualClose = true;
    this.clearTimers();
    if (this.ws) {
      if (this.ws.readyState === WebSocket.OPEN) {
        this.sendJson({ type: "stop" });
      }
      this.ws.close();
      this.ws = null;
    }
  }

  private sendJson(payload: Record<string, unknown>): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload));
    }
  }

  private clearTimers(): void {
    if (this.retryTimer !== null) {
      window.clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
    if (this.pingTimer !== null) {
      window.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }
}
