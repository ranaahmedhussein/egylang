"""Google Gemini Live API real-time speech-to-speech provider."""

from contextlib import AsyncExitStack
import logging
from typing import AsyncIterator

from google import genai
from google.genai import types

from app.config import Settings
from app.language import LanguageMode, build_system_instruction
from app.providers.base import (
    AudioOutEvent,
    InterruptEvent,
    ProviderErrorEvent,
    StateEvent,
    TranscriptOutEvent,
    TurnCompleteEvent,
    VoiceEvent,
    VoiceProvider,
    VoiceSession,
)
from app.session import AssistantState

logger = logging.getLogger(__name__)


def _classify_provider_error(exc: Exception) -> tuple[str, str, bool]:
    """Convert raw SDK / WebSocket errors into clear, secret-free user guidance."""
    raw = str(exc)
    lowered = raw.lower()
    if "api_key" in lowered or "api key" in lowered or "401" in lowered or "403" in lowered:
        return (
            "invalid_api_key",
            "Gemini API key is missing or invalid. Add a free key from Google AI Studio "
            "(https://aistudio.google.com/apikey) to .env as GEMINI_API_KEY.",
            False,
        )
    if "429" in lowered or "resource_exhausted" in lowered or "quota" in lowered:
        return (
            "rate_limit",
            "Gemini Live free-tier rate limit reached. Wait a few seconds before reconnecting.",
            True,
        )
    if "1008" in lowered or "policy" in lowered:
        return (
            "policy_or_model_error",
            f"Gemini Live rejected the session (1008). Verify GEMINI_LIVE_MODEL "
            f"and your Google AI Studio project permissions. Details: {raw[:180]}",
            False,
        )
    return ("connection_error", f"Live voice connection interrupted: {raw[:200]}", True)


class GeminiLiveSession(VoiceSession):
    """Wraps a bidirectional `client.aio.live.connect` WebSocket session."""

    def __init__(
        self,
        settings: Settings,
        language_mode: LanguageMode = LanguageMode.AUTO,
        initial_context: str = "",
    ) -> None:
        self._settings = settings
        self._language_mode = language_mode
        self._initial_context = initial_context
        self._exit_stack = AsyncExitStack()
        self._client: genai.Client | None = None
        self._session = None
        self._closed = False
        self._is_speaking = False

    async def connect(self) -> None:
        if not self._settings.has_gemini_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not configured. Get a free key without a credit card at "
                "https://aistudio.google.com/apikey and place it in .env."
            )

        self._client = genai.Client(
            api_key=self._settings.gemini_api_key,
            http_options={"api_version": "v1beta"},
        )

        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=types.Content(
                parts=[types.Part(text=build_system_instruction(self._language_mode))]
            ),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=self._settings.gemini_voice_name
                    )
                )
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    disabled=False,
                    start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_HIGH,
                    end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
                    prefix_padding_ms=self._settings.vad_prefix_padding_ms,
                    silence_duration_ms=self._settings.vad_silence_duration_ms,
                )
            ),
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow()
            ),
        )

        self._session = await self._exit_stack.enter_async_context(
            self._client.aio.live.connect(
                model=self._settings.gemini_live_model,
                config=config,
            )
        )

        if self._initial_context.strip():
            await self._session.send_client_content(
                turns=types.Content(
                    role="user",
                    parts=[types.Part(text=self._initial_context)],
                ),
                turn_complete=False,
            )

    async def send_audio(self, pcm_16k: bytes) -> None:
        if self._closed or self._session is None or not pcm_16k:
            return
        await self._session.send_realtime_input(
            audio=types.Blob(data=pcm_16k, mime_type="audio/pcm;rate=16000")
        )

    async def end_audio_stream(self) -> None:
        """Notify server VAD when user mutes microphone mid-utterance."""
        if self._closed or self._session is None:
            return
        await self._session.send_realtime_input(audio_stream_end=True)

    async def send_text(self, text: str, end_of_turn: bool = True) -> None:
        if self._closed or self._session is None or not text.strip():
            return
        await self._session.send_client_content(
            turns=types.Content(role="user", parts=[types.Part(text=text.strip())]),
            turn_complete=end_of_turn,
        )

    async def receive_events(self) -> AsyncIterator[VoiceEvent]:
        if self._session is None:
            return

        try:
            # `session.receive()` terminates after each interaction turn, so loop across turns.
            while not self._closed:
                received_any = False
                async for msg in self._session.receive():
                    received_any = True
                    if self._closed:
                        break
                    for event in self._translate_server_message(msg):
                        yield event
                if not received_any:
                    break
        except Exception as exc:
            if not self._closed:
                logger.warning("Gemini Live receive loop ended with error: %s", exc)
                code, message, recoverable = _classify_provider_error(exc)
                yield ProviderErrorEvent(message=message, code=code, recoverable=recoverable)

    def _translate_server_message(self, msg: types.LiveServerMessage) -> list[VoiceEvent]:
        events: list[VoiceEvent] = []
        sc = msg.server_content
        if not sc:
            return events

        if sc.interrupted:
            self._is_speaking = False
            events.append(InterruptEvent(reason="user_barge_in"))
            events.append(StateEvent(AssistantState.LISTENING))

        if sc.input_transcription:
            t_text = sc.input_transcription.text or ""
            t_fin = bool(sc.input_transcription.finished)
            if t_text or t_fin:
                events.append(TranscriptOutEvent(role="user", text=t_text, finished=t_fin))
            if t_fin and not self._is_speaking:
                events.append(StateEvent(AssistantState.THINKING))

        if sc.model_turn and sc.model_turn.parts:
            for part in sc.model_turn.parts:
                if part.inline_data and part.inline_data.data:
                    if not self._is_speaking:
                        self._is_speaking = True
                        events.append(StateEvent(AssistantState.SPEAKING))
                    events.append(AudioOutEvent(pcm_bytes=part.inline_data.data, sample_rate=24000))

        if sc.output_transcription:
            o_text = sc.output_transcription.text or ""
            o_fin = bool(sc.output_transcription.finished)
            if o_text or o_fin:
                events.append(TranscriptOutEvent(role="assistant", text=o_text, finished=o_fin))

        if sc.turn_complete:
            self._is_speaking = False
            events.append(TurnCompleteEvent())
            events.append(StateEvent(AssistantState.LISTENING))

        return events

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._is_speaking = False
        await self._exit_stack.aclose()
        self._session = None


class GeminiLiveProvider(VoiceProvider):
    """Provider implementation for Google Gemini Live API."""

    name = "gemini_live"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def create_session(
        self,
        language_mode: LanguageMode = LanguageMode.AUTO,
        initial_context: str = "",
    ) -> GeminiLiveSession:
        return GeminiLiveSession(
            settings=self._settings,
            language_mode=language_mode,
            initial_context=initial_context,
        )
