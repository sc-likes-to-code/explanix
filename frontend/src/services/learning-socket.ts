/**
 * WebSocket connection to /ws/learning/{session_id}.
 *
 * - Authenticates with an AUTH first message (never a token in the URL)
 * - Reconnects with capped exponential backoff unless closed deliberately
 *   or rejected (4401 / 4404)
 * - Heartbeat PING every 20 s
 */

import { wsUrl } from "@/lib/env";
import { getAccessToken } from "@/services/api-client";
import type { ClientMessage, SessionEvent, ServerControlMessage } from "@/types/events";

export type SocketStatus = "idle" | "connecting" | "open" | "reconnecting" | "closed" | "rejected";

interface Handlers {
  onEvent: (event: SessionEvent) => void;
  onStatus?: (status: SocketStatus) => void;
}

const NON_RETRYABLE = new Set([4401, 4404, 4400]);

export class LearningSocket {
  private socket: WebSocket | null = null;
  private attempts = 0;
  private closedByClient = false;
  private heartbeat: ReturnType<typeof setInterval> | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private queue: ClientMessage[] = [];
  private ready = false;

  constructor(
    private readonly sessionId: string,
    private readonly handlers: Handlers,
  ) {}

  connect() {
    this.closedByClient = false;
    this.open();
  }

  private setStatus(status: SocketStatus) {
    this.handlers.onStatus?.(status);
  }

  private open() {
    this.setStatus(this.attempts === 0 ? "connecting" : "reconnecting");
    const socket = new WebSocket(wsUrl(`/ws/learning/${this.sessionId}`));
    this.socket = socket;
    this.ready = false;

    socket.onopen = async () => {
      const token = await getAccessToken();
      socket.send(JSON.stringify({ type: "AUTH", token } satisfies ClientMessage));
    };

    socket.onmessage = (message) => {
      let data: SessionEvent | ServerControlMessage;
      try {
        data = JSON.parse(message.data as string);
      } catch {
        return;
      }
      if (data.type === "READY") {
        this.ready = true;
        this.attempts = 0;
        this.setStatus("open");
        this.flush();
        this.heartbeat = setInterval(() => this.send({ type: "PING" }), 20_000);
        return;
      }
      if (data.type === "PONG") return;
      this.handlers.onEvent(data as SessionEvent);
    };

    socket.onclose = (event) => {
      this.cleanupTimers();
      this.ready = false;
      if (this.closedByClient) return this.setStatus("closed");
      if (NON_RETRYABLE.has(event.code)) return this.setStatus("rejected");
      const delay = Math.min(10_000, 500 * 2 ** this.attempts);
      this.attempts += 1;
      this.setStatus("reconnecting");
      this.retryTimer = setTimeout(() => this.open(), delay);
    };
  }

  send(message: ClientMessage) {
    if (this.ready && this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(message));
    } else if (message.type !== "PING") {
      this.queue.push(message);
    }
  }

  get isOpen() {
    return this.ready;
  }

  private flush() {
    const pending = this.queue;
    this.queue = [];
    pending.forEach((m) => this.send(m));
  }

  private cleanupTimers() {
    if (this.heartbeat) clearInterval(this.heartbeat);
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.heartbeat = null;
    this.retryTimer = null;
  }

  close() {
    this.closedByClient = true;
    this.cleanupTimers();
    this.socket?.close(1000);
    this.socket = null;
  }
}
