"""Abstract provider contracts so voice backends can be swapped cleanly."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import AsyncIterator

from app.language import LanguageMode
from app.session import AssistantState


@dataclass
class AudioOutEvent:
    pcm_bytes: bytes
    sample_rate: int = 24000


@dataclass
class TranscriptOutEvent:
    role: str  # "user" | "assistant"
    text: str
    finished: bool = False


@dataclass
class StateEvent:
    state: AssistantState


@dataclass
class InterruptEvent:
    reason: str = "user_barge_in"


@dataclass
class TurnCompleteEvent:
    pass


@dataclass
class ProviderErrorEvent:
    message: str
    code: str = "provider_error"
    recoverable: bool = True


VoiceEvent = (
    AudioOutEvent
    | TranscriptOutEvent
    | StateEvent
    | InterruptEvent
    | TurnCompleteEvent
    | ProviderErrorEvent
)


class VoiceSession(ABC):
    """Active bidirectional real-time voice session."""

    @abstractmethod
    async def connect(self) -> None:
        """Open upstream connection to the AI voice provider."""

    @abstractmethod
    async def send_audio(self, pcm_16k: bytes) -> None:
        """Stream a chunk of 16 kHz mono 16-bit PCM audio upstream."""

    @abstractmethod
    async def send_text(self, text: str, end_of_turn: bool = True) -> None:
        """Send a text turn or context restoration message."""

    @abstractmethod
    def receive_events(self) -> AsyncIterator[VoiceEvent]:
        """Yield normalized real-time events from the provider."""

    @abstractmethod
    async def close(self) -> None:
        """Close the upstream voice session cleanly."""


class VoiceProvider(ABC):
    """Factory creating real-time VoiceSession instances."""

    name: str

    @abstractmethod
    def create_session(
        self,
        language_mode: LanguageMode = LanguageMode.AUTO,
        initial_context: str = "",
    ) -> VoiceSession:
        """Create a configured, unstarted voice session."""
