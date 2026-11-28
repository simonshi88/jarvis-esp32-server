// AudioContext runs at 16 kHz. Emit raw signed PCM16 LE, never WebM/MediaRecorder.
class PcmCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samples = [];
    this.active = true;
    this.port.onmessage = ({data}) => {
      if (data.type === "flush") {
        this.active = false;
        this.emit();
        this.port.postMessage({type: "flushed"});
      }
    };
  }
  emit() {
    if (!this.samples.length) return;
    const buffer = new ArrayBuffer(this.samples.length * 2);
    const view = new DataView(buffer);
    this.samples.forEach((value, index) => {
      const clipped = Math.max(-1, Math.min(1, value));
      view.setInt16(index * 2, clipped < 0 ? clipped * 32768 : clipped * 32767, true);
    });
    this.samples = [];
    this.port.postMessage({type: "pcm", buffer}, [buffer]);
  }
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (this.active && channel) {
      for (const value of channel) {
        this.samples.push(value);
        if (this.samples.length === 960) this.emit();
      }
    }
    return true;
  }
}
registerProcessor("pcm-capture", PcmCapture);
