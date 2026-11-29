import type { ConfigResponse, Helpline } from '../types/contracts';

export const MOCK_CONFIG: ConfigResponse = {
  telephony: 'mock',
  transcripts: 'captions',
  intent: 'rules',
  demo: true,
  sim_speed: 1,
  version: '0.1.0',
};

export type ScenarioName = 'airline' | 'card' | 'pf';

export const MOCK_HELPLINES: Helpline[] = [
  {
    id: 'airline_refund_demo',
    display_name: 'SkyWay Airlines (simulated)',
    category: 'airline',
    simulated: true,
    goals: [
      { id: 'refund_status', label: 'Refund for a flight' },
      { id: 'cancel_booking', label: 'Cancel a booking' },
      { id: 'talk_to_agent', label: 'Talk to an executive' },
    ],
    numbers: [
      {
        id: 'main', e164: '+9118005550101', type: 'toll_free', hours: '24x7', languages: ['hi', 'en'],
        source_url: 'http://ivr-sandbox:8100/directory', source_domain: 'ivr-sandbox', verified_on: '2026-11-29', open_now: true,
      },
    ],
  },
  {
    id: 'pf_transfer_demo',
    display_name: 'Provident Fund helpline (simulated)',
    category: 'government',
    simulated: true,
    goals: [
      { id: 'pf_transfer', label: 'Transfer PF to a new employer' },
      { id: 'pf_withdrawal', label: 'Withdraw PF' },
      { id: 'pf_balance', label: 'Check PF balance' },
    ],
    numbers: [
      {
        id: 'main', e164: '+9118005550202', type: 'toll_free', hours: '24x7', languages: ['hi', 'en'],
        source_url: 'http://ivr-sandbox:8100/directory', source_domain: 'ivr-sandbox', verified_on: '2026-11-29', open_now: true,
      },
    ],
  },
  {
    id: 'credit_card_demo',
    display_name: 'Apex Bank credit card (simulated)',
    category: 'bank',
    simulated: true,
    goals: [
      { id: 'card_dispute', label: 'Dispute a card transaction' },
      { id: 'card_block', label: 'Block a lost card' },
      { id: 'card_bill', label: 'Bill and balance' },
    ],
    numbers: [
      {
        id: 'main', e164: '+9118005550303', type: 'toll_free', hours: '24x7', languages: ['hi', 'en'],
        source_url: 'http://ivr-sandbox:8100/directory', source_domain: 'ivr-sandbox', verified_on: '2026-11-29', open_now: true,
      },
    ],
  },
];

export const SCENARIO_HELPLINE: Record<ScenarioName, { helpline: string; goal: string }> = {
  airline: { helpline: 'airline_refund_demo', goal: 'refund_status' },
  card: { helpline: 'credit_card_demo', goal: 'card_dispute' },
  pf: { helpline: 'pf_transfer_demo', goal: 'pf_transfer' },
};

export const SCENARIO_PREFILL: Record<ScenarioName, string> = {
  airline: 'Mujhe airline se refund ka status pata karna hai',
  card: 'Credit card par galat charge laga hai, shikayat karni hai',
  pf: 'Mera PF transfer atka hua hai',
};
