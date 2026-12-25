export type AssistantState =
  | "idle"
  | "connecting"
  | "listening"
  | "thinking"
  | "speaking"
  | "reconnecting"
  | "error";

export type LanguageMode = "auto" | "masri" | "mixed" | "english";

export interface TranscriptTurn {
  id: string;
  role: "user" | "assistant" | "system";
  text: string;
  timestamp: string;
  is_final: boolean;
}

export interface SessionInfo {
  session_id: string;
  provider: string;
  model: string;
  language: LanguageMode;
}

export interface HealthResponse {
  status: string;
  provider: string;
  model: string;
  voice: string;
  api_key_configured: boolean;
  language_modes: LanguageMode[];
}

export interface ErrorPayload {
  code: string;
  message: string;
  recoverable: boolean;
}
