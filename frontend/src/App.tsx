import { useCallback, useEffect, useRef, useState } from "react";
import { Globe, type GlobeEvents } from "./globe/Globe";
import { connect, playerId, type Connection } from "./net/socket";
import type { Command, GameConfig, Settlement, Snapshot } from "./types";
import DuelPanel from "./ui/DuelPanel";
import SettlementPanel from "./ui/SettlementPanel";
import TopBar from "./ui/TopBar";
import UnitPanel from "./ui/UnitPanel";
import Lobby from "./ui/Lobby";
import GameOver from "./ui/GameOver";
import BasePanel from "./ui/BasePanel";
import { GameAudio, readAudioSettings, saveAudioSettings } from "./audio/audio";

export default function App() {
  const [config, setConfig] = useState<GameConfig | null>(null);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [status, setStatus] = useState<string | null>("Connecting…");
  const [error, setError] = useState<string | null>(null);
  const [audioSettings, setAudioSettings] = useState(readAudioSettings);
  const audio = useRef<GameAudio | null>(null);
  const [selectedUnits, setSelectedUnits] = useState<Set<string>>(new Set());
  const [selectedSettlement, setSelectedSettlement] = useState<string | null>(null);

  const host = useRef<HTMLDivElement>(null);
  const globe = useRef<Globe | null>(null);
  const connection = useRef<Connection | null>(null);
  const events = useRef<GlobeEvents>(null!);
  const focused = useRef<{ home: boolean; duel: string | null }>({ home: false, duel: null });

  const send = (command: Command) => connection.current?.send(command);
  const restart = () => send({ type: "restart_match" });
  const selectBase = useCallback((base: Settlement) => {
    setSelectedSettlement(base.id);
    setSelectedUnits(new Set());
    globe.current?.focus(base.lat, base.lon);
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (!snap || snap.result || event.defaultPrevented || event.repeat || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return;
      if (event.target instanceof Element && event.target.closest("input, textarea, select, [contenteditable]")) return;
      if (!/^[1-9]$/.test(event.key)) return;
      const base = snap.settlements.filter((s) => s.owner === snap.you.id && !s.duel)[Number(event.key) - 1];
      if (!base) return;
      event.preventDefault();
      selectBase(base);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [snap, selectBase]);

  events.current = {
    pickUnits(ids) {
      const mine = new Set(snap?.units.filter((u) => u.owner === snap.you.id).map((u) => u.id));
      setSelectedUnits(new Set(ids.filter((id) => mine.has(id))));
    },
    pickSettlement(id) {
      setSelectedSettlement(id);
      setSelectedUnits(new Set());
    },
    pickGround(lat, lon) {
      if (snap?.you.named && !snap.lobby.started) {
        send({ type: "found_first_settlement", lat, lon });
      } else {
        setSelectedUnits(new Set());
        setSelectedSettlement(null);
      }
    },
    orderMove(lat, lon) {
      if (selectedUnits.size) send({ type: "move_units", unit_ids: [...selectedUnits], lat, lon });
    },
  };

  useEffect(() => {
    audio.current = new GameAudio(audioSettings);
    const unlock = () => { void audio.current?.unlock(); };
    const onVisibility = () => { if (document.hidden) audio.current?.stop(); };
    window.addEventListener("pointerdown", unlock);
    window.addEventListener("keydown", unlock);
    document.addEventListener("visibilitychange", onVisibility);
    globe.current = new Globe(host.current!, () => events.current);
    connection.current = connect(
      playerId(),
      (message) => {
        if (message.type === "welcome") { audio.current?.reconnect(); setConfig(message.config); }
        else if (message.type === "error") setError(message.message);
        else { audio.current?.observe(message); setSnap(message); }
      },
      setStatus,
    );
    return () => {
      connection.current?.close();
      globe.current?.dispose();
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
      document.removeEventListener("visibilitychange", onVisibility);
      audio.current?.dispose();
    };
  }, []);

  useEffect(() => {
    audio.current?.setVolumes(audioSettings);
    saveAudioSettings(audioSettings);
  }, [audioSettings]);

  useEffect(() => {
    if (!error) return;
    const timer = window.setTimeout(() => setError(null), 3500);
    return () => window.clearTimeout(timer);
  }, [error]);

  useEffect(() => {
    if (!snap || !config) return;
    globe.current?.update(snap, config.mars_radius_km, selectedUnits, selectedSettlement);
  }, [snap, config, selectedUnits, selectedSettlement]);

  useEffect(() => {
    if (!snap) return;
    const live = new Set(snap.units.map((u) => u.id));
    setSelectedUnits((selected) => [...selected].every((id) => live.has(id))
      ? selected : new Set([...selected].filter((id) => live.has(id))));
  }, [snap]);

  // Point the camera at a new settlement or duel once, and open its panel.
  useEffect(() => {
    focused.current = { home: false, duel: null };
    setSelectedSettlement(null);
    setSelectedUnits(new Set());
    setError(null);
  }, [snap?.lobby.round_id]);

  useEffect(() => {
    if (!snap) return;
    const home = snap.settlements.find((s) => s.owner === snap.you.id && !s.duel);
    if (home && !focused.current.home) {
      focused.current.home = true;
      globe.current?.focus(home.lat, home.lon);
      setSelectedSettlement(home.id);
    }
    const duelId = snap.duel?.owner === snap.you.id ? snap.duel.settlements.optimized : null;
    if (duelId !== focused.current.duel) {
      focused.current.duel = duelId;
      const site = snap.settlements.find((s) => s.id === duelId);
      if (site) {
        globe.current?.focus(0, site.lon);
        setSelectedSettlement(site.id);
      }
    }
  }, [snap]);

  const settlement = snap?.settlements.find((s) => s.id === selectedSettlement);
  const myUnits = snap?.units.filter((u) => u.owner === snap.you.id) ?? [];
  const eliminated = snap?.lobby.started && !snap.result && !snap.settlements.some((s) => s.owner === snap.you.id && !s.duel);

  return (
    <div className="app">
      <div className="globe" ref={host} />
      {snap && config && (
        <>
          <TopBar snap={snap} config={config} onGameSpeed={(speed) => send({ type: "set_game_speed", speed })} audioSettings={audioSettings} onAudioChange={setAudioSettings} onRestart={restart} onStartDuel={(seed) => send({ type: "start_duel", seed })} onShowSun={() => {
            setSelectedSettlement(null); setSelectedUnits(new Set()); globe.current?.focusSun();
          }} />
          <DuelPanel snap={snap} onSelect={setSelectedSettlement} onStop={() => send({ type: "stop_duel" })} />
          <BasePanel bases={snap.settlements.filter((s) => s.owner === snap.you.id && !s.duel)}
            selected={selectedSettlement} onSelect={selectBase} />
          {!snap.lobby.started && <Lobby snap={snap} config={config} send={send} />}
          {settlement && !snap.result && (
            <SettlementPanel
              settlement={settlement}
              config={config}
              credits={snap.you.credits}
              mine={settlement.owner === snap.you.id}
              send={send}
            />
          )}
          <UnitPanel
            units={myUnits}
            selected={selectedUnits}
            onSelect={(id) => setSelectedUnits(new Set([id]))}
            onFound={(unit_id) => send({ type: "found_settlement", unit_id })}
          />
          {snap.result && <GameOver result={snap.result} canRestart={snap.lobby.host_id === snap.you.id} onRestart={restart} />}
        </>
      )}
      <div className="messages">
        {status && <p className="panel">{status}</p>}
        {eliminated && <p className="panel">Your colony has fallen. You can keep watching the match.</p>}
        {error && <p className="panel warning">{error}</p>}
        {selectedUnits.size > 0 && <p className="panel">Right-click to move {selectedUnits.size} unit(s).</p>}
      </div>
      <p className="controls">Drag to orbit · scroll to zoom · shift-drag to box-select · right-click to move · 1–9 select base</p>
    </div>
  );
}
