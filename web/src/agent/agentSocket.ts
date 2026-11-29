import { wsUrl } from '../api/callSocket';
import type { AgentClientMessage, AgentServerMessage } from '../types/contracts';

export interface AgentHandlers {
  onOpen(): void;
  onMessage(m: AgentServerMessage): void;
  onAudio(buf: ArrayBuffer): void;
  onClose(): void;
}

export interface AgentConnection {
  send(m: AgentClientMessage): boolean;
  sendAudio(buf: ArrayBuffer): void;
  close(): void;
}

export type AgentConnectFn = (h: AgentHandlers) => AgentConnection;

/** WebSocket to /sandbox/ws/agent (nginx strips /sandbox). Reconnects every 2 s. */
export const connectAgentSocket: AgentConnectFn = (h) => {
  let ws: WebSocket | null = null;
  let closed = false;
  let timer: number | undefined;

  const open = () => {
    if (closed) return;
    let sock: WebSocket;
    try {
      sock = new WebSocket(wsUrl('/sandbox/ws/agent'));
    } catch {
      timer = window.setTimeout(open, 2000);
      return;
    }
    sock.binaryType = 'arraybuffer';
    ws = sock;
    sock.onopen = () => h.onOpen();
    sock.onmessage = (m: MessageEvent) => {
      if (typeof m.data === 'string') {
        try {
          h.onMessage(JSON.parse(m.data) as AgentServerMessage);
        } catch {
          /* ignore malformed */
        }
      } else if (m.data instanceof ArrayBuffer) {
        h.onAudio(m.data);
      }
    };
    sock.onclose = () => {
      if (ws === sock) ws = null;
      if (closed) return;
      h.onClose();
      timer = window.setTimeout(open, 2000);
    };
    sock.onerror = () => undefined;
  };
  open();

  return {
    send(m) {
      if (!ws || ws.readyState !== WebSocket.OPEN) return false;
      ws.send(JSON.stringify(m));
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
