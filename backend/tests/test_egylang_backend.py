"""Backend unit and WebSocket integration tests for EgyLang."""

from pathlib import Path
import sys
from typing import AsyncIterator

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.language import LanguageMode, build_system_instruction
from app.main import create_app
from app.providers.gemini_live import GeminiLiveSession
from google.genai import types
from app.providers.base import (
    AudioOutEvent,
    InterruptEvent,
    StateEvent,
    TranscriptOutEvent,
    TurnCompleteEvent,
    VoiceEvent,
    VoiceProvider,
    VoiceSession,
)
from app.session import AssistantState, ConversationSession


class FakeVoiceSession(VoiceSession):
    def __init__(self, initial_context: str = "") -> None:
        self.initial_context = initial_context
        self.received_audio: list[bytes] = []
        self.received_texts: list[str] = []
        self.closed = False
        self._events: list[VoiceEvent] = []

    async def connect(self) -> None:
        pass

    async def send_audio(self, pcm_16k: bytes) -> None:
        self.received_audio.append(pcm_16k)

    async def send_text(self, text: str, end_of_turn: bool = True) -> None:
        self.received_texts.append(text)

    async def receive_events(self) -> AsyncIterator[VoiceEvent]:
        yield TranscriptOutEvent(role="user", text="ازيك يا صاحبي", finished=True)
        yield StateEvent(AssistantState.SPEAKING)
        yield AudioOutEvent(pcm_bytes=b"\x01\x02\x03\x04", sample_rate=24000)
        yield TranscriptOutEvent(role="assistant", text="أهلاً بيك! تمام الحمد لله", finished=True)
        yield InterruptEvent(reason="user_barge_in")
        yield TurnCompleteEvent()
        yield StateEvent(AssistantState.LISTENING)

    async def close(self) -> None:
        self.closed = True


class FakeVoiceProvider(VoiceProvider):
    name = "fake_live"

    def __init__(self) -> None:
        self.sessions: list[FakeVoiceSession] = []

    def create_session(
        self,
        language_mode: LanguageMode = LanguageMode.AUTO,
        initial_context: str = "",
    ) -> FakeVoiceSession:
        session = FakeVoiceSession(initial_context=initial_context)
        self.sessions.append(session)
        return session


def test_health_never_exposes_secret():
    settings = Settings(gemini_api_key="super-secret-value")
    provider = FakeVoiceProvider()
    client = TestClient(create_app(settings=settings, provider=provider))

    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["api_key_configured"] is True
    assert "super-secret-value" not in resp.text


def test_language_instructions_forbid_msa():
    prompt = build_system_instruction(LanguageMode.AUTO)
    assert "Egyptian Arabic" in prompt
    assert "الفصحى" in prompt
    assert "code-switching" in prompt


def test_session_history_and_context_summary():
    conv = ConversationSession()
    conv.append_user_chunk("عندي ", finished=False)
    conv.append_user_chunk("meeting بكرة", finished=True)
    conv.append_assistant_chunk("تمام، تحب نجهزله إزاي؟", finished=True)

    summary = conv.build_context_summary()
    assert "User: عندي meeting بكرة" in summary
    assert "EgyLang: تمام، تحب نجهزله إزاي؟" in summary


def test_websocket_voice_flow_and_barge_in():
    settings = Settings(gemini_api_key="test-key")
    provider = FakeVoiceProvider()
    client = TestClient(create_app(settings=settings, provider=provider))

    with client.websocket_connect("/ws/voice?language=auto") as ws:
        connecting = ws.receive_json()
        assert connecting == {"type": "state", "state": "connecting"}

        session_info = ws.receive_json()
        assert session_info["type"] == "session_info"
        assert session_info["language"] == "auto"

        state_msg = ws.receive_json()
        assert state_msg == {"type": "state", "state": "listening"}

        # Receive streamed events from FakeVoiceSession
        user_tr = ws.receive_json()
        assert user_tr["type"] == "transcript"
        assert user_tr["turn"]["role"] == "user"

        speaking = ws.receive_json()
        assert speaking == {"type": "state", "state": "speaking"}

        audio_bytes = ws.receive_bytes()
        assert audio_bytes == b"\x01\x02\x03\x04"

        assistant_tr = ws.receive_json()
        assert assistant_tr["type"] == "transcript"
        assert assistant_tr["turn"]["role"] == "assistant"

        interrupt = ws.receive_json()
        assert interrupt == {"type": "interrupt", "reason": "user_barge_in"}

        listening = ws.receive_json()
        assert listening == {"type": "state", "state": "listening"}

        # Client sends binary mic audio, text, & ping
        ws.send_bytes(b"\x10\x20" * 160)
        ws.send_json({"type": "text", "text": "عامل إيه؟"})
        thinking = ws.receive_json()
        assert thinking["type"] == "transcript"
        assert ws.receive_json() == {"type": "state", "state": "thinking"}

        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}

        # Switch language mode -> should reconnect provider session with preserved context
        ws.send_json({"type": "language", "mode": "mixed"})
        assert ws.receive_json() == {"type": "state", "state": "reconnecting"}
        re_info = ws.receive_json()
        assert re_info["type"] == "session_info"
        assert re_info["language"] == "mixed"
        assert ws.receive_json() == {"type": "state", "state": "listening"}

    assert provider.sessions[0].received_audio == [b"\x10\x20" * 160]
    assert provider.sessions[0].received_texts == ["عامل إيه؟"]
    assert provider.sessions[0].closed is True
    assert "عامل إيه؟" in provider.sessions[1].initial_context


def test_gemini_live_message_translation_and_barge_in():
    session = GeminiLiveSession(settings=Settings(gemini_api_key="dummy"))

    speaking_msg = types.LiveServerMessage(
        server_content=types.LiveServerContent(
            model_turn=types.Content(
                role="model",
                parts=[
                    types.Part(
                        inline_data=types.Blob(data=b"\x00\x01", mime_type="audio/pcm;rate=24000")
                    )
                ],
            ),
            output_transcription=types.Transcription(text="أهلاً بيك", finished=False),
        )
    )
    events = session._translate_server_message(speaking_msg)
    assert any(isinstance(e, StateEvent) and e.state == AssistantState.SPEAKING for e in events)
    assert any(isinstance(e, AudioOutEvent) and e.pcm_bytes == b"\x00\x01" for e in events)
    assert any(isinstance(e, TranscriptOutEvent) and e.text == "أهلاً بيك" for e in events)

    barge_in_msg = types.LiveServerMessage(
        server_content=types.LiveServerContent(interrupted=True)
    )
    barge_events = session._translate_server_message(barge_in_msg)
    assert any(isinstance(e, InterruptEvent) for e in barge_events)
    assert any(isinstance(e, StateEvent) and e.state == AssistantState.LISTENING for e in barge_events)
