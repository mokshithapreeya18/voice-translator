// Small audio helpers for "My voice": turn a microphone recording into a 16 kHz mono 16-bit WAV file. No dependencies, runs in the browser and in node (tests).
export const TARGET_RATE = 16000;

// Average-downsample (a box filter, so no harsh aliasing) from `rate` to 16 kHz.
export function downsample(samples, rate, target = TARGET_RATE) {
  if (!samples || !samples.length) return new Float32Array(0);
  if (!rate || rate <= target) return Float32Array.from(samples);
  const ratio = rate / target;
  const n = Math.floor(samples.length / ratio);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * ratio), b = Math.min(samples.length, Math.max(a + 1, Math.floor((i + 1) * ratio)));
    let s = 0;
    for (let j = a; j < b; j++) s += samples[j];
    out[i] = s / (b - a);
  }
  return out;
}

// Loudness of a block, 0..1 (root mean square).
export function rms(samples) {
  if (!samples || !samples.length) return 0;
  let s = 0;
  for (let i = 0; i < samples.length; i++) s += samples[i] * samples[i];
  return Math.sqrt(s / samples.length);
}

// True when the recording is (almost) silence: nothing worth cloning.
export function isSilent(samples, floor = 0.006) { return rms(samples) < floor; }

// Float samples (-1..1) to a WAV file (ArrayBuffer): 16-bit little-endian, mono.
export function encodeWav(samples, rate = TARGET_RATE) {
  const n = samples.length;
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, "data"); v.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) {
    const x = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
  }
  return buf;
}

// Whole pipeline: raw microphone samples at `rate` -> { wav: ArrayBuffer, secs, silent }.
export function toWav(samples, rate) {
  const s = downsample(samples, rate);
  return { wav: encodeWav(s, TARGET_RATE), secs: s.length / TARGET_RATE, silent: isSilent(s) };
}
