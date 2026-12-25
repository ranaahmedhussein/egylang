export interface AudioEngineCallbacks {
  onMicAudio: (pcmBuffer: ArrayBuffer) => void;
  onInputLevel: (level: number) => void;
  onOutputLevel: (level: number) => void;
}

/**
 * Manages browser microphone capture (16 kHz PCM16) and speaker playback (24 kHz PCM16)
 * using dedicated AudioWorklet threads for low latency and instant barge-in flushing.
 */
export class AudioEngine {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private micNode: AudioWorkletNode | null = null;
  private playerNode: AudioWorkletNode | null = null;
  private callbacks: AudioEngineCallbacks;

  constructor(callbacks: AudioEngineCallbacks) {
    this.callbacks = callbacks;
  }

  async start(): Promise<void> {
    if (this.context) return;

    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });

    this.context = new AudioContext();
    if (this.context.state === "suspended") {
      await this.context.resume();
    }

    await Promise.all([
      this.context.audioWorklet.addModule("/audio/mic-processor.js"),
      this.context.audioWorklet.addModule("/audio/player-processor.js"),
    ]);

    this.sourceNode = this.context.createMediaStreamSource(this.stream);
    this.micNode = new AudioWorkletNode(this.context, "mic-processor");
    this.playerNode = new AudioWorkletNode(this.context, "player-processor");

    this.micNode.port.onmessage = (event) => {
      const msg = event.data;
      if (!msg) return;
      if (typeof msg.level === "number") {
        this.callbacks.onInputLevel(msg.level);
      }
      if (msg.type === "audio" && msg.pcm) {
        this.callbacks.onMicAudio(msg.pcm);
      }
    };

    this.playerNode.port.onmessage = (event) => {
      const msg = event.data;
      if (msg && msg.type === "level" && typeof msg.level === "number") {
        this.callbacks.onOutputLevel(msg.level);
      }
    };

    // Route mic -> worklet (do NOT connect micNode to destination to prevent feedback)
    this.sourceNode.connect(this.micNode);
    this.playerNode.connect(this.context.destination);
  }

  playPcmChunk(pcmBuffer: ArrayBuffer): void {
    if (!this.playerNode) return;
    this.playerNode.port.postMessage({ type: "audio", pcm: pcmBuffer }, [pcmBuffer]);
  }

  flushPlayback(): void {
    this.playerNode?.port.postMessage({ type: "clear" });
    this.callbacks.onOutputLevel(0);
  }

  setMuted(muted: boolean): void {
    this.micNode?.port.postMessage({ muted });
    if (muted) {
      this.callbacks.onInputLevel(0);
    }
  }

  async stop(): Promise<void> {
    this.flushPlayback();
    this.sourceNode?.disconnect();
    this.micNode?.disconnect();
    this.playerNode?.disconnect();

    this.stream?.getTracks().forEach((track) => track.stop());

    if (this.context) {
      await this.context.close();
    }

    this.sourceNode = null;
    this.micNode = null;
    this.playerNode = null;
    this.stream = null;
    this.context = null;
    this.callbacks.onInputLevel(0);
    this.callbacks.onOutputLevel(0);
  }
}
