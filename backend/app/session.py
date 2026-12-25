"""Conversation session and transcript history management."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import uuid


class AssistantState(str, Enum):
    IDLE = "idle"
    CONNECTING = "connecting"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    RECONNECTING = "reconnecting"
    ERROR = "error"


@dataclass
class TranscriptTurn:
    id: str
    role: str  # "user" | "assistant" | "system"
    text: str
    timestamp: str
    is_final: bool = True


@dataclass
class ConversationSession:
    """Tracks active session state and conversation history for context continuity."""

    session_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    state: AssistantState = AssistantState.IDLE
    turns: list[TranscriptTurn] = field(default_factory=list)
    _pending_user_text: str = ""
    _pending_assistant_text: str = ""

    def append_user_chunk(self, text: str, finished: bool = False) -> TranscriptTurn | None:
        if text:
            self._pending_user_text = self._merge_transcript(self._pending_user_text, text)
        if not self._pending_user_text.strip():
            return None
        turn = self._upsert_pending("user", self._pending_user_text, is_final=finished)
        if finished:
            self._pending_user_text = ""
        return turn

    def append_assistant_chunk(self, text: str, finished: bool = False) -> TranscriptTurn | None:
        if text:
            self._pending_assistant_text = self._merge_transcript(self._pending_assistant_text, text)
        if not self._pending_assistant_text.strip():
            return None
        turn = self._upsert_pending("assistant", self._pending_assistant_text, is_final=finished)
        if finished:
            self._pending_assistant_text = ""
        return turn

    def finalize_pending_turns(self) -> list[TranscriptTurn]:
        """Mark any open partial transcripts as final (e.g. on turn complete or interruption)."""
        finalized: list[TranscriptTurn] = []
        if self._pending_user_text.strip():
            finalized.append(self._upsert_pending("user", self._pending_user_text, is_final=True))
            self._pending_user_text = ""
        if self._pending_assistant_text.strip():
            finalized.append(
                self._upsert_pending("assistant", self._pending_assistant_text, is_final=True)
            )
            self._pending_assistant_text = ""
        return finalized

    def add_user_text(self, text: str) -> TranscriptTurn:
        turn = TranscriptTurn(
            id=uuid.uuid4().hex[:10],
            role="user",
            text=text.strip(),
            timestamp=self._now_iso(),
            is_final=True,
        )
        self.turns.append(turn)
        return turn

    def clear(self) -> None:
        self.turns.clear()
        self._pending_user_text = ""
        self._pending_assistant_text = ""

    def build_context_summary(self, max_turns: int = 10) -> str:
        """Build a compact history prompt to restore context after a reconnect."""
        recent = [t for t in self.turns if t.is_final and t.role in {"user", "assistant"}][-max_turns:]
        if not recent:
            return ""
        lines = ["Previous conversation context (continue naturally without repeating):"]
        for turn in recent:
            speaker = "User" if turn.role == "user" else "EgyLang"
            lines.append(f"{speaker}: {turn.text}")
        return "\n".join(lines)

    def _upsert_pending(self, role: str, text: str, is_final: bool) -> TranscriptTurn:
        if self.turns and self.turns[-1].role == role and not self.turns[-1].is_final:
            self.turns[-1].text = text.strip()
            self.turns[-1].is_final = is_final
            self.turns[-1].timestamp = self._now_iso()
            return self.turns[-1]

        turn = TranscriptTurn(
            id=uuid.uuid4().hex[:10],
            role=role,
            text=text.strip(),
            timestamp=self._now_iso(),
            is_final=is_final,
        )
        self.turns.append(turn)
        return turn

    @staticmethod
    def _merge_transcript(existing: str, chunk: str) -> str:
        if not existing:
            return chunk
        if chunk.startswith(existing):
            return chunk
        return existing + chunk

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()
