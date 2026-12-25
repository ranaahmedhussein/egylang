/**
 * AudioWorkletProcessor that plays streamed 24 kHz Int16 PCM audio from Gemini Live
 * through a lock-free ring buffer with instant barge-in flush support.
 */
class PlayerProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.sourceRate = 24000;
    // ~15 seconds capacity at 24 kHz
    this.capacity = 24000 * 15;
    this.ring = new Float32Array(this.capacity);
    this.readPos = 0;
    this.writePos = 0;
    this.available = 0;
    this.phase = 0;
    this.lastSample = 0;
    this.frameCounter = 0;

    this.port.onmessage = (event) => {
      const msg = event.data;
      if (!msg) return;
      if (msg.type === "clear") {
        this.readPos = 0;
        this.writePos = 0;
        this.available = 0;
        this.phase = 0;
        this.lastSample = 0;
        this.port.postMessage({ type: "level", level: 0 });
      } else if (msg.type === "audio" && msg.pcm) {
        const int16 = new Int16Array(msg.pcm);
        for (let i = 0; i < int16.length; i++) {
          if (this.available >= this.capacity) {
            // Drop oldest sample if buffer overflows
            this.readPos = (this.readPos + 1) % this.capacity;
            this.available--;
          }
          this.ring[this.writePos] = int16[i] / 32768;
          this.writePos = (this.writePos + 1) % this.capacity;
          this.available++;
        }
      }
    };
  }

  process(_inputs, outputs) {
    const output = outputs[0];
    if (!output || output.length === 0) return true;

    const outChannel = output[0];
    const step = this.sourceRate / sampleRate;
    let sumSq = 0;

    for (let i = 0; i < outChannel.length; i++) {
      if (this.available <= 0) {
        outChannel[i] = 0;
        continue;
      }

      const current = this.ring[this.readPos];
      const nextPos = (this.readPos + 1) % this.capacity;
      const next = this.available > 1 ? this.ring[nextPos] : current;
      const sample = current + (next - current) * this.phase;
      outChannel[i] = sample;
      sumSq += sample * sample;
      this.lastSample = sample;

      this.phase += step;
      while (this.phase >= 1 && this.available > 0) {
        this.phase -= 1;
        this.readPos = (this.readPos + 1) % this.capacity;
        this.available--;
      }
    }

    // Mirror mono output across any extra output channels
    for (let ch = 1; ch < output.length; ch++) {
      output[ch].set(outChannel);
    }

    this.frameCounter++;
    if (this.frameCounter % 4 === 0) {
      const rms = Math.min(1, Math.sqrt(sumSq / outChannel.length) * 3.5);
      this.port.postMessage({ type: "level", level: rms });
    }

    return true;
  }
}

registerProcessor("player-processor", PlayerProcessor);
