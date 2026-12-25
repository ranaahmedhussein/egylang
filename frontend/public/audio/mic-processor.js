/**
 * AudioWorkletProcessor that downsamples microphone input from the hardware
 * AudioContext sampleRate to 16 kHz Int16 PCM and emits ~40ms frames + RMS level.
 */
class MicProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.targetRate = 16000;
    this.chunkSamples = 640; // 40ms @ 16kHz
    this.buffer = new Int16Array(this.chunkSamples);
    this.writeIndex = 0;
    this.phase = 0;
    this.muted = false;

    this.port.onmessage = (event) => {
      if (event.data && typeof event.data.muted === "boolean") {
        this.muted = event.data.muted;
      }
    };
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || input.length === 0 || !input[0]) {
      return true;
    }

    if (this.muted) {
      this.port.postMessage({ type: "level", level: 0 });
      return true;
    }

    const channel = input[0];
    const ratio = sampleRate / this.targetRate;

    let sumSq = 0;
    for (let i = 0; i < channel.length; i++) {
      sumSq += channel[i] * channel[i];
    }
    const rms = Math.min(1, Math.sqrt(sumSq / channel.length) * 4);

    // Linear interpolation resampling from native sampleRate -> 16 kHz
    while (this.phase < channel.length) {
      const idx = Math.floor(this.phase);
      const frac = this.phase - idx;
      const s0 = channel[idx];
      const s1 = idx + 1 < channel.length ? channel[idx + 1] : s0;
      const sample = s0 + (s1 - s0) * frac;
      const clamped = Math.max(-1, Math.min(1, sample));
      this.buffer[this.writeIndex++] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;

      if (this.writeIndex >= this.chunkSamples) {
        const out = this.buffer.slice(0);
        this.port.postMessage({ type: "audio", pcm: out.buffer, level: rms }, [out.buffer]);
        this.writeIndex = 0;
      }
      this.phase += ratio;
    }
    this.phase -= channel.length;

    return true;
  }
}

registerProcessor("mic-processor", MicProcessor);
