"""FastAPI app: websocket per player, health check, duel endpoint, and the tick loop."""
import asyncio
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app import config
from app.energy.optimizer import warm_up
from app.game.room import GameRoom
from app.game.view import build_view, static_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("marscharge")

PLAYER_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
MAX_MESSAGE_CHARS = 4000
MAX_QUEUE = 1000
SEND_TIMEOUT_S = 1.0


class Server:
    def __init__(self):
        self.room = GameRoom()
        self.sockets: dict[str, WebSocket] = {}
        self._sending: set[str] = set()
        self._tasks: set[asyncio.Task] = set()
        # Ticks (which include solver calls) run off the event loop. One worker, awaited, so the
        # room is only ever mutated by one tick at a time.
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tick")

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        period = 1.0 / config.TICK_HZ
        every = config.TICK_HZ // config.BROADCAST_HZ
        deadline = loop.time()
        while True:
            try:
                snapshots = await loop.run_in_executor(
                    self._executor, self._tick_and_view, tuple(self.sockets), every)
                self._flush_errors()
                for player_id, payload in snapshots:
                    self._spawn(self.send(player_id, payload))
            except Exception:
                log.exception("tick failed")
            deadline += period
            delay = deadline - loop.time()
            if delay < -1.0:          # fell badly behind: don't try to catch up
                deadline = loop.time()
            await asyncio.sleep(max(0.0, delay))

    def _flush_errors(self) -> None:
        while self.room.errors:
            player_id, message = self.room.errors.popleft()
            self._spawn(self.send(player_id, {"type": "error", "message": message}, drop=False))

    def _tick_and_view(self, player_ids: tuple[str, ...], every: int) -> list[tuple[str, dict]]:
        self.room.tick()
        if self.room.ticks % every:
            return []
        return [(pid, build_view(self.room, pid)) for pid in player_ids if pid in self.room.players]

    def connect_player(self, player_id: str):
        player = self.room.join(player_id)
        if player is not None:
            player.connected = True
        return player

    def _spawn(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def send(self, player_id: str, payload: dict, drop: bool = True) -> None:
        """Snapshots are dropped while the previous one is still in flight."""
        socket = self.sockets.get(player_id)
        if socket is None or (drop and player_id in self._sending):
            return
        if drop:
            self._sending.add(player_id)
        try:
            await asyncio.wait_for(socket.send_text(json.dumps(payload)), SEND_TIMEOUT_S)
        except Exception:
            if self.sockets.get(player_id) is socket:
                await socket.close()
        finally:
            if drop:
                self._sending.discard(player_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    warm_up()
    server = Server()
    app.state.server = server
    task = asyncio.create_task(server.run())
    yield
    task.cancel()


app = FastAPI(title="MarsCharge", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


class DuelRequest(BaseModel):
    player_id: str
    seed: int = Field(config.DUEL_SEED, ge=0, lt=2**31)


@app.post("/api/duel", status_code=202)
async def start_duel(body: DuelRequest) -> dict:
    room: GameRoom = app.state.server.room
    if body.player_id not in room.players:
        raise HTTPException(404, "unknown player: connect to /ws/{player_id} first")
    room.submit(body.player_id, {"type": "start_duel", "seed": body.seed})
    return {"status": "queued", "seed": body.seed}


@app.websocket("/ws/{player_id}")
async def websocket(socket: WebSocket, player_id: str) -> None:
    server: Server = socket.app.state.server
    await socket.accept()
    if not PLAYER_ID.match(player_id):
        await socket.close(4000, "invalid player id")
        return
    # Joining can evict an idle player, so it runs on the tick thread, between ticks.
    player = await asyncio.get_running_loop().run_in_executor(
        server._executor, server.connect_player, player_id)
    if player is None:
        if server.room.participants:
            await socket.close(4003, "match already started")
        else:
            await socket.close(4001, "room is full")
        return
    old = server.sockets.pop(player_id, None)
    server.sockets[player_id] = socket
    try:
        await socket.send_text(json.dumps({"type": "welcome", "player_id": player_id,
                                           "config": static_config()}))
        if old is not None:
            try:
                await old.close(4002, "connected from another tab")
            except Exception:
                pass
        while server.sockets.get(player_id) is socket:
            text = await socket.receive_text()
            if server.sockets.get(player_id) is not socket:
                break
            if len(text) > MAX_MESSAGE_CHARS or len(server.room.queue) >= MAX_QUEUE:
                continue
            try:
                message = json.loads(text)
            except (ValueError, RecursionError):
                continue
            if isinstance(message, dict):
                server.room.submit(player_id, message)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        if server.sockets.get(player_id) is socket:
            del server.sockets[player_id]
        if player_id not in server.sockets:
            player.connected = False
