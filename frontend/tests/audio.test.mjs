import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { GameAudio, readAudioSettings, saveAudioSettings } from "../src/audio/audio.ts";

const contexts = [];
class FakeContext {
  currentTime = 1;
  state = "running";
  destination = {};
  gains = [];
  sources = [];
  constructor() { contexts.push(this); }
  createGain() {
    const gain = { gain: { value: 1, setValueAtTime(v) { this.value = v; } }, connect() {}, disconnect() {} };
    this.gains.push(gain);
    return gain;
  }
  createBufferSource() {
    const source = { connect() {}, disconnect() {}, start(...args) { this.started = args; }, stop() { this.stopped = true; } };
    this.sources.push(source);
    return source;
  }
  async resume() {}
  async close() {}
  async decodeAudioData() { return { duration: 20 }; }
}
const flush = () => new Promise((resolve) => setImmediate(resolve));
const snapshot = (cursor, events = [], round = 0) => ({
  sound_cursor: cursor, sound_events: events.map(([id, sound]) => ({ id, sound, t: 0 })), lobby: { round_id: round },
});

beforeEach(() => {
  contexts.length = 0;
  globalThis.AudioContext = FakeContext;
  globalThis.document = { hidden: false };
  globalThis.fetch = async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(8) });
  const saved = new Map();
  globalThis.localStorage = { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, v) };
});

test("satellite launch is one-third gain; victory starts at second 3", async () => {
  const audio = new GameAudio({ effects: 0.8, music: 0.3 });
  await audio.unlock(); await flush();
  audio.play("satellite_launch"); await flush();
  assert.equal(contexts[0].gains[2].gain.value, 1 / 3);
  assert.equal(contexts[0].gains[0].gain.value, 0.8);
  audio.play("win_game"); await flush();
  assert.deepEqual(contexts[0].sources.at(-1).started, [0, 3]);
  audio.dispose();
});

test("snapshots deduplicate events; reconnect and new rounds discard history", async () => {
  const audio = new GameAudio({ effects: 1, music: 1 });
  await audio.unlock(); await flush();
  audio.observe(snapshot(1, [[1, "unit_purchase"]])); // first snapshot is a baseline
  assert.equal(contexts[0].sources.length, 0);
  const update = snapshot(2, [[1, "unit_purchase"], [2, "upgrade_base"]]);
  audio.observe(update); await flush();
  audio.observe(update); await flush();
  assert.equal(contexts[0].sources.length, 1);
  audio.reconnect();
  audio.observe(update); await flush();
  audio.observe(snapshot(1, [[1, "unit_purchase"]], 1)); await flush();
  assert.equal(contexts[0].sources.length, 1);
  audio.dispose();
});

test("mute, hidden tabs, cooldown and settings persistence", async () => {
  saveAudioSettings({ effects: 0, music: 0.42 });
  assert.deepEqual(readAudioSettings(), { effects: 0, music: 0.42 });
  localStorage.setItem("marscharge.audio", '{"effects":9,"music":-1}');
  assert.deepEqual(readAudioSettings(), { effects: 1, music: 0 });
  localStorage.setItem("marscharge.audio", "broken");
  assert.deepEqual(readAudioSettings(), { effects: 0.7, music: 0.5 });
  const audio = new GameAudio({ effects: 0, music: 0.42 });
  await audio.unlock(); await flush();
  audio.play("unit_purchase"); await flush();
  assert.equal(contexts[0].sources.length, 0);
  audio.setVolumes({ effects: 0.6, music: 0.42 });
  audio.play("laser_tank"); audio.play("laser_tank"); await flush();
  assert.equal(contexts[0].sources.length, 1);
  assert.equal(contexts[0].gains[1].gain.value, 0.42);
  document.hidden = true;
  audio.observe(snapshot(0)); audio.observe(snapshot(1, [[1, "unit_purchase"]])); await flush();
  document.hidden = false;
  audio.observe(snapshot(1, [[1, "unit_purchase"]])); await flush();
  assert.equal(contexts[0].sources.length, 1);
  audio.dispose();
});
