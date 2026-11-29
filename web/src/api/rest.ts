import type {
  ConfigResponse,
  CreateCallRequest,
  CreateCallResponse,
  Helpline,
  IntentResponse,
} from '../types/contracts';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = '';
    try {
      const body = await res.json();
      detail = typeof body?.detail === 'string' ? body.detail : '';
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, detail || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export const realRest = {
  async getConfig(): Promise<ConfigResponse> {
    return json<ConfigResponse>(await fetch('/api/config'));
  },
  async getHelplines(): Promise<Helpline[]> {
    return json<Helpline[]>(await fetch('/api/helplines'));
  },
  async intent(text: string): Promise<IntentResponse> {
    return json<IntentResponse>(
      await fetch('/api/intent', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      }),
    );
  },
  /** false only when the server definitely does not know the call (404). */
  async callExists(callId: string): Promise<boolean> {
    try {
      const res = await fetch(`/api/calls/${encodeURIComponent(callId)}`);
      return res.status !== 404;
    } catch {
      return true; // server unreachable: let the socket keep retrying
    }
  },
  async createCall(req: CreateCallRequest): Promise<CreateCallResponse> {
    return json<CreateCallResponse>(
      await fetch('/api/calls', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(req),
      }),
    );
  },
};

export type Rest = typeof realRest;
