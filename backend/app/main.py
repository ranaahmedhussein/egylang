"""FastAPI server exposing health checks and real-time voice WebSocket streaming."""

import asyncio
from dataclasses import asdict
import json
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.language import LanguageMode
from app.providers import create_voice_provider
from app.providers.base import (
    AudioOutEvent,
    InterruptEvent,
    ProviderErrorEvent,
    StateEvent,
    TranscriptOutEvent,
    TurnCompleteEvent,
    VoiceProvider,
    VoiceSession,
)
from app.session import AssistantState, ConversationSession

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("egylang.server")


def create_app(
    settings: Settings | None = None,
    provider: VoiceProvider | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    voice_provider = provider or create_voice_provider(cfg)

    app = FastAPI(
        title="EgyLang Voice Agent API",
        version="0.1.0",
        description="Real-time Egyptian Arabic, English, and code-switched voice assistant.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.frontend_origin, "http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    async def health() -> dict:
        return {
            "status": "ok",
            "provider": voice_provider.name,
            "model": cfg.gemini_live_model,
            "voice": cfg.gemini_voice_name,
            "api_key_configured": cfg.has_gemini_key,
            "language_modes": [m.value for m in LanguageMode],
        }

    @app.websocket("/ws/voice")
    async def voice_ws(websocket: WebSocket, language: str = "auto") -> None:
        await websocket.accept()
        conv = ConversationSession()
        lang_mode = _parse_language_mode(language)
        active_session: VoiceSession | None = None
        receive_task: asyncio.Task | None = None
        is_muted = False

        async def send_json(payload: dict) -> None:
            await websocket.send_text(json.dumps(payload, ensure_ascii=False))

        async def set_state(state: AssistantState) -> None:
            conv.state = state
            await send_json({"type": "state", "state": state.value})

        async def pump_provider_events(v_session: VoiceSession) -> None:
            try:
                async for event in v_session.receive_events():
                    if isinstance(event, AudioOutEvent):
                        await websocket.send_bytes(event.pcm_bytes)
                    elif isinstance(event, TranscriptOutEvent):
                        turn = (
                            conv.append_user_chunk(event.text, event.finished)
                            if event.role == "user"
                            else conv.append_assistant_chunk(event.text, event.finished)
                        )
                        if turn:
                            await send_json({"type": "transcript", "turn": asdict(turn)})
                    elif isinstance(event, InterruptEvent):
                        for finalized in conv.finalize_pending_turns():
                            await send_json({"type": "transcript", "turn": asdict(finalized)})
                        await send_json({"type": "interrupt", "reason": event.reason})
                    elif isinstance(event, TurnCompleteEvent):
                        for finalized in conv.finalize_pending_turns():
                            await send_json({"type": "transcript", "turn": asdict(finalized)})
                    elif isinstance(event, StateEvent):
                        await set_state(event.state)
                    elif isinstance(event, ProviderErrorEvent):
                        await send_json(
                            {
                                "type": "error",
                                "code": event.code,
                                "message": event.message,
                                "recoverable": event.recoverable,
                            }
                        )
                        await set_state(AssistantState.ERROR)
            except asyncio.CancelledError:
                pass
            except WebSocketDisconnect:
                pass
            except Exception as exc:
                logger.exception("Error forwarding provider events: %s", exc)

        async def start_provider_session(restore_history: bool = False) -> bool:
            nonlocal active_session, receive_task
            if receive_task:
                receive_task.cancel()
                await asyncio.gather(receive_task, return_exceptions=True)
                receive_task = None
            if active_session:
                await active_session.close()
                active_session = None

            await set_state(
                AssistantState.RECONNECTING if restore_history else AssistantState.CONNECTING
            )
            context = conv.build_context_summary() if restore_history else ""
            candidate = voice_provider.create_session(
                language_mode=lang_mode,
                initial_context=context,
            )
            try:
                await candidate.connect()
            except Exception as exc:
                await send_json(
                    {
                        "type": "error",
                        "code": "connect_failed",
                        "message": str(exc),
                        "recoverable": cfg.has_gemini_key,
                    }
                )
                await set_state(AssistantState.ERROR)
                return False

            active_session = candidate
            await send_json(
                {
                    "type": "session_info",
                    "session_id": conv.session_id,
                    "provider": voice_provider.name,
                    "model": cfg.gemini_live_model,
                    "language": lang_mode.value,
                }
            )
            await set_state(AssistantState.LISTENING)
            receive_task = asyncio.create_task(pump_provider_events(active_session))
            return True

        try:
            connected = await start_provider_session(restore_history=False)
            if not connected:
                # Keep socket open briefly so client receives the structured error cleanly.
                while True:
                    msg = await websocket.receive()
                    if msg.get("type") == "websocket.disconnect":
                        break
                    if msg.get("text"):
                        data = json.loads(msg["text"])
                        if data.get("type") == "reconnect":
                            if await start_provider_session(restore_history=bool(conv.turns)):
                                break
                if not active_session:
                    return

            while True:
                message = await websocket.receive()
                if message.get("type") == "websocket.disconnect":
                    break

                raw_bytes = message.get("bytes")
                if raw_bytes is not None:
                    if not is_muted and active_session is not None:
                        await active_session.send_audio(raw_bytes)
                    continue

                raw_text = message.get("text")
                if raw_text is None:
                    continue

                data = json.loads(raw_text)
                msg_type = data.get("type")

                if msg_type == "ping":
                    await send_json({"type": "pong"})
                elif msg_type == "mute":
                    is_muted = bool(data.get("muted", False))
                    if is_muted and active_session and hasattr(active_session, "end_audio_stream"):
                        await active_session.end_audio_stream()
                elif msg_type == "text":
                    user_text = str(data.get("text", "")).strip()
                    if user_text and active_session is not None:
                        turn = conv.add_user_text(user_text)
                        await send_json({"type": "transcript", "turn": asdict(turn)})
                        await set_state(AssistantState.THINKING)
                        await active_session.send_text(user_text, end_of_turn=True)
                elif msg_type == "language":
                    lang_mode = _parse_language_mode(str(data.get("mode", "auto")))
                    await start_provider_session(restore_history=True)
                elif msg_type == "reconnect":
                    await start_provider_session(restore_history=True)
                elif msg_type == "clear":
                    conv.clear()
                    await start_provider_session(restore_history=False)
                elif msg_type == "stop":
                    break

        except WebSocketDisconnect:
            logger.info("Client disconnected from /ws/voice (%s)", conv.session_id)
        except Exception as exc:
            logger.exception("Unexpected error in /ws/voice: %s", exc)
        finally:
            if receive_task:
                receive_task.cancel()
                await asyncio.gather(receive_task, return_exceptions=True)
            if active_session:
                await active_session.close()

    return app


def _parse_language_mode(raw: str) -> LanguageMode:
    try:
        return LanguageMode(raw.strip().lower())
    except ValueError:
        return LanguageMode.AUTO


app = create_app()
