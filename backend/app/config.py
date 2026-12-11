"""Every balance and timing constant lives here."""

# --- Time ---------------------------------------------------------------
HOUR_SECONDS = 10.0                # real seconds per game-hour
HOURS_PER_SOL = 24
SOL_SECONDS = HOUR_SECONDS * HOURS_PER_SOL
TICK_HZ = 10
BROADCAST_HZ = 5
GAME_SPEED_MIN = 0.25
GAME_SPEED_MAX = 4.0
GAME_SPEED_STEP = 0.25
GAME_SPEED_DEFAULT = 1.0
SUBSOLAR_LAT = 0.0                 # equinox: keeps the duel sites symmetric
SUBSOLAR_LON_START = 0.0           # subsolar longitude at t = 0

# --- Planet -------------------------------------------------------------
MARS_RADIUS_KM = 3389.5

# --- Players ------------------------------------------------------------
MAX_PLAYERS = 4
PLAYER_COLORS = ["#4fc3f7", "#81c784", "#ffd54f", "#ba68c8"]
START_CREDITS = 500.0
PLAYER_NAME_MAX_LENGTH = 24
MIN_LANDING_SPACING_KM = 650.0
CONQUEST_MIN_PLAYERS = 2
CONQUEST_SETTLEMENT_OWNERS = 1
VICTORY_LIFETIME_CREDITS = 25_000.0
FOG_CELL_DEGREES = 2

# --- Starter settlement -------------------------------------------------
START_PANELS = 4
PANEL_PEAK_KW = 20.0
START_BATTERY_KWH = 200.0
START_SOC_FRACTION = 0.8
BATTERY_C_RATE = 0.25                # max charge/discharge kW per kWh of capacity (200 kWh -> 50 kW)
BATTERY_POWER_KW = START_BATTERY_KWH * BATTERY_C_RATE
BATTERY_ROUND_TRIP_EFF = 0.95
GEN_MAX_KW = 40.0
GEN_MIN_KW = 10.0
GEN_START_COST = 5.0               # credits per start
FUEL_COST_PER_KWH = 1.0
BASE_LOAD_KW = 5.0
START_SATELLITES = 1
SAT_LOAD_KW = 10.0
SAT_INCOME_PER_HOUR = 27.0         # tripled satellite income
START_CHARGER_KW = 25.0
MIN_SETTLEMENT_SPACING_KM = 150.0
SETTLEMENT_HP = 300
SETTLEMENT_VISION_KM = 500.0
COLONY_PANELS = 1
COLONY_BATTERY_KWH = 50.0

# --- Build costs --------------------------------------------------------
SAT_LAUNCH_ENERGY_KWH = 150.0      # first launch; each satellite you own adds the step below
SAT_LAUNCH_ENERGY_STEP_KWH = 100.0
PANEL_COST = 120.0                 # first extra panel; each panel beyond the starter set costs more
PANEL_COST_GROWTH = 1.05
MAX_PANELS = 40
BATTERY_UPGRADE_KWH = 200.0
BATTERY_UPGRADE_COSTS = [200.0, 350.0, 600.0, 900.0, 1300.0]
CHARGER_UPGRADE_KW = 25.0
CHARGER_UPGRADE_COST = 150.0
MAX_CHARGER_UPGRADES = 6
MAX_SATELLITES = 10
TURRET_COST = 250.0
MAX_TURRETS = 3
TURRET_DAMAGE = 22
TURRET_RANGE_KM = 460.0
TURRET_FIRE_RATE = 6.0            # shots per game-hour

# --- Units --------------------------------------------------------------
# Speed in km per game-hour, fire rate in shots per game-hour.
UNIT_TYPES = {
    "infantry": {"cost": 50.0, "hp": 60, "speed": 450.0, "battery": 25.0, "range_km_full": 5000.0,
                 "charge_kw": 5.0, "vision_km": 300.0, "damage": 12,
                 "range_km": 320.0, "fire_rate": 8.0, "shot_kwh": 0.18},
    "drone": {"cost": 90.0, "hp": 40, "speed": 1200.0, "battery": 37.5, "range_km_full": 7500.0,
              "charge_kw": 8.0, "vision_km": 700.0, "damage": 14,
              "range_km": 380.0, "fire_rate": 7.0, "shot_kwh": 0.3},
    "tank": {"cost": 150.0, "hp": 200, "speed": 660.0, "battery": 100.0, "range_km_full": 6250.0,
             "charge_kw": 20.0, "vision_km": 350.0, "damage": 26,
             "range_km": 420.0, "fire_rate": 5.0, "shot_kwh": 0.65},
    "pioneer": {"cost": 300.0, "hp": 80, "speed": 720.0, "battery": 150.0, "range_km_full": 8750.0,
                "charge_kw": 20.0, "vision_km": 400.0},
}
COUNTERS = {"infantry": "drone", "drone": "tank", "tank": "infantry"}
COUNTER_DAMAGE_MULTIPLIER = 1.75
AUTO_RECHARGE_FRACTION = 0.2
MAX_UNITS_PER_PLAYER = 60
DOCK_RADIUS_KM = 160.0
UNIT_SPAWN_OFFSET_KM = 120.0
UNIT_CHARGE_DEADLINE_H = 10.0      # game-hours a docked unit allows for a full charge
UNIT_TRICKLE_KW = 0.4              # roof-panel charge of an undocked, parked unit at full sun

# --- Storms -------------------------------------------------------------
STORM_SEED = 7
STORM_MEAN_INTERVAL_H = 12.0       # Poisson process, game-hours
STORM_RADIUS_KM = (400.0, 1200.0)
STORM_SPEED_KMH = (30.0, 90.0)     # km per game-hour
STORM_INTENSITY = (0.3, 0.8)
STORM_LIFETIME_H = (18.0, 60.0)
STORM_MAX_LAT = 50.0
STORM_CORE_FRACTION = 0.6          # full attenuation inside core, linear fade to the rim
STORM_RAMP_H = 3.0                 # fade-in / fade-out

# --- Energy control -----------------------------------------------------
SIM_STEP_H = 0.05                  # fixed physics step
HORIZON_STEPS = 24                 # 1 h each
FORECAST_NOISE = 0.05              # relative std-dev of solar forecast, grows over horizon
NAIVE_GEN_ON_SOC = 0.25
NAIVE_GEN_OFF_SOC = 0.60
WEAR_COST_PER_KWH = 0.02           # per kWh of battery throughput
UNMET_PENALTY_PER_KWH = 50.0
MISSED_CHARGE_PENALTY_PER_KWH = 20.0
TERMINAL_SHORTFALL_PENALTY = 1.6   # per kWh below the starting charge at horizon end
RESERVE_SOC_FRACTION = 0.05
RESERVE_PENALTY_PER_KWH = 3.0
SOLVER = "CBC"                     # MIP backend for pywraplp
SOLVER_TIME_LIMIT_MS = 30          # safety net only: hitting it costs plan quality
CHARGE_DEADLINE_MARGIN_H = 0.5     # plan to finish this early, as insurance
BINARY_STEPS = 3                   # generator on/off is integral this far ahead, relaxed beyond
SAT_UPTIME_BONUS_PER_KWH = 0.05    # tie-breaker only: satellites are shed when their power costs more than they earn
TERMINAL_MIN_SOC_FRACTION = 0.25   # the horizon never targets less stored energy than this
HISTORY_SAMPLE_H = 0.5

# --- Duel / benchmark ---------------------------------------------------
DUEL_SEED = 42
DUEL_SOLS = 5
DUEL_SPEED = 8.0                   # duel game-hours per room game-hour (5 sols in 2.5 min)
DUEL_START_LOCAL_H = 8.0           # local solar time when the duel begins
DUEL_SITE_LAT = 4.0                # sites mirrored at +/- this latitude
DUEL_PANELS = 4
DUEL_SATELLITES = 1
DUEL_BATTERY_KWH = 200.0
DUEL_CHARGER_KW = 50.0
DUEL_START_SOC_FRACTION = 0.5
DUEL_ARRIVALS_PER_SOL = 7
DUEL_ARRIVAL_ENERGY_KWH = (8.0, 30.0)
DUEL_ARRIVAL_SLACK_H = (8.0, 16.0)
DUEL_ARRIVAL_MAX_KW = 20.0
# Scripted storms: (start hour after duel start, km west of the sites, speed, radius, intensity, lifetime h)
DUEL_STORMS = [
    (0.0, 1700.0, 55.0, 800.0, 0.75, 55.0),
    (62.0, 1500.0, 70.0, 700.0, 0.65, 45.0),
]
