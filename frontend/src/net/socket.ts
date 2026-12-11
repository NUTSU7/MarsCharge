import type { Command, ServerMessage } from "../types";

const KEY = "marscharge.player";

export function playerId(): string {
  const fromUrl = new URLSearchParams(location.search).get("player");
  if (fromUrl) return fromUrl;
  const random = () => "p" + Math.random().toString(36).slice(2, 10);
  try {
    const stored = localStorage.getItem(KEY) ?? random();
    localStorage.setItem(KEY, stored);
    return stored;
  } catch {
    return random();
  }
}

const FINAL_CLOSES: Record<number, string> = {
  4000: "Invalid player id",
  4001: "The room is full",
  4002: "This player connected from another tab",
  4003: "Match already started. Reconnect using your original player id.",
};

export interface Connection {
  send(command: Command): void;
  close(): void;
}

export function connect(
  id: string,
  onMessage: (message: ServerMessage) => void,
  onStatus: (status: string | null) => void,
): Connection {
  let socket: WebSocket;
  let closed = false;
  let retry: number | undefined;

  const open = () => {
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(`${scheme}://${location.host}/ws/${encodeURIComponent(id)}`);
    socket.onopen = () => onStatus(null);
    socket.onmessage = (event) => onMessage(JSON.parse(event.data));
    socket.onclose = (event) => {
      if (closed) return;
      const final = FINAL_CLOSES[event.code];
      onStatus(final ?? "Reconnecting…");
      if (!final) retry = window.setTimeout(open, 1500);
    };
  };
  open();

  return {
    send(command) {
      if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(command));
    },
    close() {
      closed = true;
      window.clearTimeout(retry);
      socket.close();
    },
  };
}
