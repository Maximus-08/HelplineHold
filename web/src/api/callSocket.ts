import type { ClientCommand, ServerEvent } from '../types/contracts';

export interface ConnectionHandlers {
  /** Fires on every (re)open. The first server frame after it is always `snapshot`. */
  onOpen(): void;
  onEvent(ev: ServerEvent): void;
  /** Binary frame: PCM16 8 kHz, the Listen-in stream. */
  onAudio(buf: ArrayBuffer): void;
  /** Socket dropped. `willRetry` tells whether a reconnect is scheduled. */
  onClose(info: { willRetry: boolean; everGotEvent: boolean }): void;
}

export interface CallConnection {
  /** Returns false when the socket is not open (the command is dropped, never queued). */
  sendCommand(cmd: ClientCommand): boolean;
  sendAudio(buf: ArrayBuffer): void;
  close(): void;
}

export type ConnectFn = (
  callId: string,
  handlers: ConnectionHandlers,
  opts: { shouldRetry: () => boolean },
) => CallConnection;

export function wsUrl(path: string): string {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  return `${proto}://${location.host}${path}`;
}

/** WebSocket to /ws/calls/{call_id} with capped exponential backoff reconnect. */
export const connectCallSocket: ConnectFn = (callId, handlers, opts) => {
  let ws: WebSocket | null = null;
  let closed = false;
  let attempt = 0;
  let everGotEvent = false;
  let timer: number | undefined;

  const open = () => {
    if (closed) return;
    let sock: WebSocket;
    try {
      sock = new WebSocket(wsUrl(`/ws/calls/${encodeURIComponent(callId)}`));
    } catch {
      scheduleRetry();
      return;
    }
    sock.binaryType = 'arraybuffer';
    ws = sock;
    sock.onopen = () => {
      attempt = 0;
      handlers.onOpen();
    };
    sock.onmessage = (m: MessageEvent) => {
      if (typeof m.data === 'string') {
        let ev: ServerEvent;
        try {
          ev = JSON.parse(m.data) as ServerEvent;
        } catch {
          return;
        }
        everGotEvent = true;
        handlers.onEvent(ev);
      } else if (m.data instanceof ArrayBuffer) {
        handlers.onAudio(m.data);
      }
    };
    sock.onclose = () => {
      if (ws === sock) ws = null;
      if (closed) return;
      const willRetry = opts.shouldRetry();
      handlers.onClose({ willRetry, everGotEvent });
      if (willRetry) scheduleRetry();
    };
    sock.onerror = () => {
      // onclose follows; nothing to log (no console noise)
    };
  };

  const scheduleRetry = () => {
    if (closed) return;
    const delay = Math.min(4000, 400 * 2 ** Math.min(attempt, 4));
    attempt += 1;
    timer = window.setTimeout(open, delay);
  };

  open();

  return {
    sendCommand(cmd) {
      if (!ws || ws.readyState !== WebSocket.OPEN) return false;
      ws.send(JSON.stringify(cmd));
      return true;
    },
    sendAudio(buf) {
      if (ws && ws.readyState === WebSocket.OPEN && ws.bufferedAmount < 64_000) ws.send(buf);
    },
    close() {
      closed = true;
      if (timer !== undefined) window.clearTimeout(timer);
      try {
        ws?.close();
      } catch {
        /* ignore */
      }
      ws = null;
    },
  };
};
