'use strict';
// Offline, English-only transcription of a 16 kHz mono PCM WAV.
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const RATE = 16000;
const rounded = seconds => Number(seconds.toFixed(2));
const failure = (reason, detail) => ({ ok: false, reason, detail });
const failed = () => failure('failed', 'The local recognizer did not finish.');
const configured = (override, base, suffix) => process.env[override] ||
  (process.env[base] && path.join(process.env[base], suffix));

function samplesFrom(file) {
  const data = fs.readFileSync(file);
  const tag = i => data.toString('latin1', i, i + 4);
  if (tag(0) !== 'RIFF' || tag(8) !== 'WAVE') return null;
  let pcm, formatOK = false;
  for (let i = 12; i + 8 <= data.length;) {
    const n = data.readUInt32LE(i + 4), start = i + 8;
    if (start + n > data.length) return null;
    if (tag(i) === 'fmt ' && n >= 16) {
      formatOK = data.readUInt16LE(start) === 1 && data.readUInt16LE(start + 2) === 1 &&
        data.readUInt32LE(start + 4) === RATE && data.readUInt16LE(start + 14) === 16;
    }
    if (tag(i) === 'data') pcm = data.subarray(start, start + n);
    i = start + n + n % 2;
  }
  if (!formatOK || !pcm || pcm.length % 2) return null;
  return Float32Array.from({ length: pcm.length / 2 }, (_, i) => pcm.readInt16LE(2 * i) / 32768);
}

function wordsOf(result, offset) {
  const words = [];
  result.tokens.forEach((token, i) => {
    const text = token.trim();
    if (!text) return;
    if (!words.length || (/^\s/u.test(token) && !/^\p{P}+$/u.test(text))) {
      words.push({ t: rounded(offset + result.timestamps[i]), text });
    } else words[words.length - 1].text += text;
  });
  return words;
}

function transcribe(file) {
  const runtime = configured('SEEDANCE_STT_ADDON', 'LOCALAPPDATA',
    'Programs/DeepSeek Harness/resources/app.asar.unpacked/dsh/node_modules/sherpa-onnx-win-x64/sherpa-onnx.node');
  if (!runtime || !fs.existsSync(runtime)) return failure('runtime-not-found', 'The local speech runtime is missing.');
  const root = configured('SEEDANCE_STT_MODELS', 'USERPROFILE', '.dsh/speech-to-text/sensevoice/models');
  const [model, tokens, vad] = ['sensevoice-onnx/model.int8.onnx', 'sensevoice-onnx/tokens.txt', 'silero/silero_vad.onnx']
    .map(name => root && path.join(root, name));
  if (![model, tokens, vad].every(p => p && fs.existsSync(p))) return failure('model-not-found', 'A local speech model file is missing.');
  let samples;
  try { samples = samplesFrom(file); } catch { /* unreadable WAV */ }
  if (!samples) return failure('not-a-wav', 'Expected a 16 kHz mono 16-bit PCM WAV.');
  const addon = require(path.resolve(runtime));
  const common = { numThreads: 2, provider: 'cpu', debug: 0 };
  const recognizer = addon.createOfflineRecognizer({ featConfig: { sampleRate: RATE, featureDim: 80 },
    modelConfig: { senseVoice: { model, language: 'en', useInverseTextNormalization: 1 }, tokens, ...common } });
  const windowSize = 512;
  const detector = addon.createVoiceActivityDetector({ sileroVad: { model: vad, threshold: 0.5,
    minSilenceDuration: 0.5, minSpeechDuration: 0.25, maxSpeechDuration: 30, windowSize },
    sampleRate: RATE, ...common }, 31.5);
  addon.voiceActivityDetectorReset(detector);
  const segments = [];
  let first = true;
  function drain() {
    while (!addon.voiceActivityDetectorIsEmpty(detector)) {
      const { start, samples: speech } = addon.voiceActivityDetectorFront(detector, false);
      const from = first ? Math.max(0, start - 0.3 * RATE) : start;
      first = false;
      const end = start + speech.length;
      const stream = addon.createOfflineStream(recognizer);
      let waveform = speech;
      if (from < start) {
        waveform = new Float32Array(start - from + speech.length);
        waveform.set(samples.subarray(from, start));
        waveform.set(speech, start - from);
      }
      addon.acceptWaveformOffline(stream, { sampleRate: RATE, samples: waveform });
      addon.decodeOfflineStream(recognizer, stream);
      const result = JSON.parse(addon.getOfflineStreamResultAsJson(stream));
      if (result.text.trim()) segments.push({ start: rounded(start / RATE), end: rounded(end / RATE),
        text: result.text.trim(), words: wordsOf(result, from / RATE) });
      addon.voiceActivityDetectorPop(detector);
    }
  }
  for (let i = 0; i < samples.length; i += windowSize) {
    addon.voiceActivityDetectorAcceptWaveform(detector, samples.subarray(i, i + windowSize));
    drain();
  }
  addon.voiceActivityDetectorFlush(detector);
  drain();
  return { ok: true, engine: 'sensevoice-local', segments };
}

// A damaged native model can terminate Node rather than throw. Keep that failure
// (and any native diagnostics) behind the same one-line JSON boundary.
let result;
try {
  if (process.argv[2] === '--decode') result = transcribe(process.argv[3]);
  else {
    const child = spawnSync(process.execPath, [__filename, '--decode', process.argv[2] || ''],
      { encoding: 'utf8', timeout: 115000, killSignal: 'SIGKILL' });
    result = child.status === 0 ? JSON.parse(child.stdout) : failed();
  }
} catch { result = failed(); }
console.log(JSON.stringify(result));
