// Mirrors docs/protocol.md.
export type UnitType = "infantry" | "drone" | "tank" | "pioneer";
export type ControllerName = "naive" | "optimized";

export interface GameConfig {
  mars_radius_km: number;
  sol_seconds: number;
  hour_seconds: number;
  game_speed: { min: number; max: number; step: number; default: number };
  costs: { charger: number; turret: number };
  upgrades: { panel_kw: number; battery_kwh: number; charger_kw: number };
  limits: { panels: number; satellites: number; charger_upgrades: number; turrets: number; players: number; player_name: number };
  min_landing_spacing_km: number;
  victory_lifetime_credits: number;
  unit_types: Record<UnitType, { cost: number; hp: number; speed: number; battery: number }>;
  duel_sols: number;
  duel_speed: number;
}

export interface Flows {
  solar_kw: number;
  solar_used_kw: number;
  gen_kw: number;
  charge_kw: number;
  discharge_kw: number;
  load_kw: number;
  ev_kw: number;
  sat_kw: number;
  unmet_kw: number;
  curtailed_kw: number;
  fuel_per_h: number;
  income_per_h: number;
}

export interface Metrics {
  fuel_credits: number;
  equalized_fuel_credits: number;
  gen_starts: number;
  peak_gen_kw: number;
  throughput_kwh: number;
  wear_credits: number;
  unmet_kwh: number;
  blackout_hours: number;
  service_pct: number;
  requests_met: number;
  requests_missed: number;
  credits_earned: number;
  curtailed_kwh: number;
  soc_kwh: number;
  net_credits: number;
}

export interface HistorySample {
  t_h: number;
  solar: number;
  gen: number;
  discharge: number;
  charge: number;
  load: number;
  soc: number;
}

export interface Settlement {
  hp: number;
  max_hp: number;
  turrets: number;
  id: string;
  owner: string;
  lat: number;
  lon: number;
  duel: ControllerName | null;
  controller: ControllerName;
  panels: number;
  satellites: number;
  next_panel_cost: number;
  launch_energy_kwh: number;
  fuel_available: boolean;
  battery: { soc_kwh: number; capacity_kwh: number; upgrades: number; next_cost: number | null };
  charger: { kw: number; upgrades: number };
  storm_attenuation: number;
  flows: Flows;
  pending_requests: number;
  // Only on your own settlements.
  metrics?: Metrics;
  history?: HistorySample[];
  solve_ms?: number;
}

export interface Unit {
  returning: boolean;
  id: string;
  owner: string;
  type: UnitType;
  lat: number;
  lon: number;
  hp: number;
  max_hp: number;
  battery_kwh: number;
  battery_max_kwh: number;
  vision_km: number;
  damage: number | null;
  range_km: number | null;
  fire_rate: number | null;
  moving: boolean;
  docked_at: string | null;
  target: [number, number] | null;
}

export interface Storm {
  id: number;
  lat: number;
  lon: number;
  radius_km: number;
  bearing: number;
  speed_kmh: number;
  intensity: number;
  duel: boolean; // scripted duel storm: affects only the duel sites
}

export interface Player {
  id: string;
  name: string;
  color: string;
  connected: boolean;
  ready: boolean;
}

export interface Duel {
  owner: string;
  seed: number;
  sols: number;
  speed: number;
  elapsed_h: number;
  finished: boolean;
  settlements: Record<ControllerName, string>;
}

export interface Snapshot {
  type: "snapshot";
  t: number;
  game_speed: number;
  subsolar_lat: number;
  subsolar_lon: number;
  you: Omit<Player, "connected" | "ready"> & { credits: number; lifetime_credits: number; named: boolean; landing: [number, number] | null; eliminated: boolean };
  players: Player[];
  settlements: Settlement[];
  units: Unit[];
  storms: Storm[];
  duel: Duel | null;
  sound_cursor: number;
  sound_events: { id: number; sound: string; t: number }[];
  lobby: { host_id: string | null; started: boolean; round_id: number };
  fog: { width: number; height: number; cells: string };
  ghosts: { id: string; owner: string; lat: number; lon: number; last_seen_t: number }[];
  orbits: { owner: string; duel: ControllerName | null; satellites: number }[];
  result: { winner_id: string | null; reason: string; players: (Pick<Player, "id" | "name" | "color"> & { lifetime_credits: number; metrics: Metrics })[] } | null;
}

export type ServerMessage =
  | Snapshot
  | { type: "welcome"; player_id: string; config: GameConfig }
  | { type: "error"; message: string };

export type Command =
  | { type: "set_game_speed"; speed: number }
  | { type: "restart_match" }
  | { type: "join_lobby"; name: string }
  | { type: "start_match" }
  | { type: "found_settlement"; unit_id: string }
  | { type: "found_first_settlement"; lat: number; lon: number }
  | { type: "build_panel" | "upgrade_battery" | "upgrade_charger" | "launch_satellite" | "build_turret"; settlement_id: string }
  | { type: "set_controller"; settlement_id: string; controller: ControllerName }
  | { type: "spawn_unit"; settlement_id: string; unit_type: UnitType }
  | { type: "move_units"; unit_ids: string[]; lat: number; lon: number }
  | { type: "start_duel"; seed: number }
  | { type: "stop_duel" };
