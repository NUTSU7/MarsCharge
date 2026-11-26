import { useEffect, useRef, useState } from "react";
import { Globe, type GlobeEvents } from "./globe/Globe";
import { connect, playerId, type Connection } from "./net/socket";
import type { Command, GameConfig, Snapshot } from "./types";
import DuelPanel from "./ui/DuelPanel";
import SettlementPanel from "./ui/SettlementPanel";
import TopBar from "./ui/TopBar";
import UnitPanel from "./ui/UnitPanel";

export default function App() {
  const [config, setConfig] = useState<GameConfig | null>(null);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [status, setStatus] = useState<string | null>("Connecting…");
  const [error, setError] = useState<string | null>(null);
  const [selectedUnits, setSelectedUnits] = useState<Set<string>>(new Set());
  const [selectedSettlement, setSelectedSettlement] = useState<string | null>(null);

  const host = useRef<HTMLDivElement>(null);
  const globe = useRef<Globe | null>(null);
  const connection = useRef<Connection | null>(null);
  const events = useRef<GlobeEvents>(null!);
  const focused = useRef<{ home: boolean; duel: string | null }>({ home: false, duel: null });

  const send = (command: Command) => connection.current?.send(command);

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
      if (snap && !snap.settlements.some((s) => s.owner === snap.you.id && !s.duel)) {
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
    globe.current = new Globe(host.current!, () => events.current);
    connection.current = connect(
      playerId(),
      (message) => {
        if (message.type === "welcome") setConfig(message.config);
        else if (message.type === "error") setError(message.message);
        else setSnap(message);
      },
      setStatus,
    );
    return () => {
      connection.current?.close();
      globe.current?.dispose();
    };
  }, []);

  useEffect(() => {
    if (!error) return;
    const timer = window.setTimeout(() => setError(null), 3500);
    return () => window.clearTimeout(timer);
  }, [error]);

  useEffect(() => {
    if (!snap || !config) return;
    globe.current?.update(snap, config.mars_radius_km, selectedUnits, selectedSettlement);
  }, [snap, config, selectedUnits, selectedSettlement]);

  // Point the camera at a new settlement or duel once, and open its panel.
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
  const homeless = snap && !snap.settlements.some((s) => s.owner === snap.you.id && !s.duel);

  return (
    <div className="app">
      <div className="globe" ref={host} />
      {snap && config && (
        <>
          <TopBar snap={snap} config={config} onStartDuel={(seed) => send({ type: "start_duel", seed })} />
          <DuelPanel snap={snap} onSelect={setSelectedSettlement} onStop={() => send({ type: "stop_duel" })} />
          {settlement && (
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
          />
        </>
      )}
      <div className="messages">
        {status && <p className="panel">{status}</p>}
        {homeless && <p className="panel">Click the planet to found your settlement.</p>}
        {error && <p className="panel warning">{error}</p>}
        {selectedUnits.size > 0 && <p className="panel">Right-click to move {selectedUnits.size} unit(s).</p>}
      </div>
      <p className="controls">Drag to orbit · scroll to zoom · shift-drag to box-select · right-click to move</p>
    </div>
  );
}
