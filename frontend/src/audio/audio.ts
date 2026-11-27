import type { Snapshot } from "../types";

export interface AudioSettings { effects: number; music: number }
const KEY = "marscharge.audio";
const DEFAULTS: AudioSettings = { effects: 0.7, music: 0.5 };
const clamp = (value: unknown, fallback: number) => typeof value === "number" && Number.isFinite(value)
  ? Math.min(1, Math.max(0, value)) : fallback;

export function readAudioSettings(): AudioSettings {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "null");
    return { effects: clamp(saved?.effects, DEFAULTS.effects), music: clamp(saved?.music, DEFAULTS.music) };
  } catch { return { ...DEFAULTS }; }
}

export function saveAudioSettings(settings: AudioSettings) {
  try { localStorage.setItem(KEY, JSON.stringify(settings)); } catch { /* Private browsing. */ }
}

const FILES: Record<string, string> = Object.fromEntries([
  "base_destroyed", "base_hit", "enemy_base_destroyed", "enemy_troop_destroyed",
  "laser_drone", "laser_infantry", "laser_tank", "lose_game", "satellite_launch",
  "settling_base", "tank_drone_destroyed", "troop_hit", "turret_fire", "unit_purchase", "upgrade_base",
].map((name) => [name, `${name}.wav`]));
FILES.win_game = "win_game.mp3";

export class GameAudio {
  private context?: AudioContext;
  private effectsBus?: GainNode;
  private musicBus?: GainNode;
  private settings: AudioSettings;
  private buffers = new Map<string, Promise<AudioBuffer>>();
  private active = new Set<AudioBufferSourceNode>();
  private lastPlayed = new Map<string, number>();
  private cursor: number | null = null;
  private round: number | null = null;
  private generation = 0;
  private disposed = false;

  constructor(settings: AudioSettings) { this.settings = settings; }

  async unlock() {
    if (this.disposed) return;
    try {
      if (!this.context) {
        this.context = new AudioContext();
        this.effectsBus = this.context.createGain();
        this.musicBus = this.context.createGain();
        this.effectsBus.connect(this.context.destination);
        this.musicBus.connect(this.context.destination);
        this.setVolumes(this.settings);
      }
      await this.context.resume();
      // User interaction unlocks audio. Decode once so gameplay never waits on a download.
      for (const name of Object.keys(FILES)) void this.buffer(name).catch(() => {});
    } catch { /* Browsers can block playback until a later user gesture. */ }
  }

  setVolumes(settings: AudioSettings) {
    this.settings = { effects: clamp(settings.effects, 0), music: clamp(settings.music, 0) };
    if (this.context) {
      this.effectsBus?.gain.setValueAtTime(this.settings.effects, this.context.currentTime);
      this.musicBus?.gain.setValueAtTime(this.settings.music, this.context.currentTime);
    }
  }

  private buffer(name: string): Promise<AudioBuffer> {
    let pending = this.buffers.get(name);
    if (!pending) {
      const context = this.context!;
      pending = fetch(`/sounds/${FILES[name]}`).then((response) => {
        if (!response.ok) throw new Error(`Audio asset unavailable: ${name}`);
        return response.arrayBuffer();
      }).then((bytes) => context.decodeAudioData(bytes));
      this.buffers.set(name, pending);
    }
    return pending;
  }

  observe(snap: Snapshot) {
    if (this.cursor === null || this.round !== snap.lobby.round_id) {
      this.stop();
      this.cursor = snap.sound_cursor;
      this.round = snap.lobby.round_id;
      return; // Initial/reconnect snapshots must not replay old sounds.
    }
    for (const event of snap.sound_events) {
      if (event.id > this.cursor && !document.hidden) this.play(event.sound);
    }
    this.cursor = Math.max(this.cursor, snap.sound_cursor);
  }

  play(name: string) {
    const context = this.context;
    if (!context || context.state !== "running" || this.settings.effects === 0 || !FILES[name] || this.disposed) return;
    const now = context.currentTime;
    const cooldown = name.startsWith("laser_") || name.endsWith("_hit") || name === "turret_fire" ? 0.18 : 0.08;
    if (now - (this.lastPlayed.get(name) ?? -Infinity) < cooldown) return;
    if (name === "win_game" || name === "lose_game") this.stop();
    this.lastPlayed.set(name, now);
    const generation = this.generation;
    void this.buffer(name).then((buffer) => {
      if (this.disposed || generation !== this.generation || document.hidden || this.settings.effects === 0
          || context.state !== "running" || context.currentTime - now > 1 || this.active.size >= 10) return;
      const offset = name === "win_game" ? 3 : 0;
      if (buffer.duration <= offset) return;
      const source = context.createBufferSource();
      const gain = context.createGain();
      gain.gain.value = name === "satellite_launch" ? 1 / 3 : 1;
      source.buffer = buffer;
      source.connect(gain);
      gain.connect(this.effectsBus!);
      source.onended = () => { this.active.delete(source); source.disconnect(); gain.disconnect(); };
      this.active.add(source);
      source.start(0, offset);
    }).catch(() => {});
  }

  stop() {
    this.generation++;
    for (const source of this.active) source.stop();
    this.active.clear();
    this.lastPlayed.clear();
  }

  reconnect() { this.stop(); this.cursor = null; this.round = null; }

  dispose() {
    this.disposed = true;
    this.stop();
    void this.context?.close();
  }
}
