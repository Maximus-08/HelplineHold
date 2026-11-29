import { realRest, type Rest } from './rest';
import { connectCallSocket, type ConnectFn } from './callSocket';
import { connectAgentSocket, type AgentConnectFn } from '../agent/agentSocket';
import { createMockApi, type MockOptions } from '../mock/mockApi';
import { mockAgentConnect } from '../mock/mockAgent';
import type { ScenarioName } from '../mock/data';

export interface Api {
  rest: Rest;
  connect: ConnectFn;
  agentConnect: AgentConnectFn;
  /** present only for ?mock=... replays (never the default) */
  mock: { prefill: string; options: MockOptions } | null;
}

let cached: Api | null = null;

export function getApi(): Api {
  if (cached) return cached;
  const q = new URLSearchParams(location.search);
  const m = q.get('mock');
  if (m) {
    const scenario: ScenarioName = m === 'card' || m === 'pf' ? m : 'airline';
    const options: MockOptions = {
      scenario,
      speed: Math.max(0.1, Number(q.get('speed')) || 1),
      at: Math.max(0, Number(q.get('at')) || 0),
      auto: q.get('auto') === '1',
    };
    const mock = createMockApi(options);
    cached = {
      rest: mock.rest,
      connect: mock.connect,
      agentConnect: mockAgentConnect,
      mock: { prefill: mock.prefill, options },
    };
  } else {
    cached = { rest: realRest, connect: connectCallSocket, agentConnect: connectAgentSocket, mock: null };
  }
  return cached;
}
