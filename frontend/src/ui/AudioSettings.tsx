import { useState } from "react";
import type { AudioSettings as Settings } from "../audio/audio";

export default function AudioSettings({ settings, onChange }: {
  settings: Settings; onChange(settings: Settings): void;
}) {
  const [open, setOpen] = useState(false);
  return <div className="audio-settings">
    <button aria-expanded={open} aria-controls="audio-settings-panel" onClick={() => setOpen(!open)}>Sound settings</button>
    {open && <section id="audio-settings-panel" className="audio-panel panel" aria-label="Audio settings">
      <h2>Audio</h2>
      <label>Sound effects <output>{Math.round(settings.effects * 100)}%</output>
        <input aria-label="Sound effects volume" type="range" min="0" max="100" value={Math.round(settings.effects * 100)}
          onChange={(e) => onChange({ ...settings, effects: Number(e.target.value) / 100 })} />
      </label>
      <label>Music <output>{Math.round(settings.music * 100)}%</output>
        <input aria-label="Music volume" type="range" min="0" max="100" value={Math.round(settings.music * 100)}
          onChange={(e) => onChange({ ...settings, music: Number(e.target.value) / 100 })} />
      </label>
      <p className="hint">Music will be added later. Your volume settings are saved.</p>
    </section>}
  </div>;
}
