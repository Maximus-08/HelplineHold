import type { SVGProps } from 'react';

const PATHS = {
  mic: 'M12 14a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v5a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0M12 16v4M9 20h6',
  micOff: 'M4 4l16 16M9 9v2a3 3 0 0 0 4.5 2.6M15 10V6a3 3 0 0 0-5.7-1.3M17 11a5 5 0 0 1-.6 2.4M12 16v4M9 20h6',
  phone:
    'M6.6 3.5 9 3l1.5 4.2-1.8 1.4a11 11 0 0 0 5.7 5.7l1.4-1.8 4.2 1.5-.5 2.4a2 2 0 0 1-2 1.6A15 15 0 0 1 5 5.5a2 2 0 0 1 1.6-2Z',
  hangup:
    'M3 13.5c5-4.2 13-4.2 18 0l-1.3 2.3-3.4-1.3v-2.5a10 10 0 0 0-6.6 0v2.5l-3.4 1.3L3 13.5Z',
  keypad: 'M6 5h.01M12 5h.01M18 5h.01M6 11h.01M12 11h.01M18 11h.01M6 17h.01M12 17h.01M18 17h.01M12 22h.01',
  volume: 'M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4Zm11 .5a4 4 0 0 1 0 4m2.500-6.500a7.500 7.500 0 0 1 0 9',
  volumeOff: 'M4 9.5v5h3.5L12 18.5v-13L7.5 9.5H4ZM16 9.500l5 5m0-5-5 5',
  lock: 'M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z',
  check: 'M5 12.500l4.500 4.500L19 7.500',
  x: 'M6 6l12 12M18 6 6 18',
  alert: 'M12 4 3 20h18L12 4Zm0 6v5m0 3h.01',
  repeat: 'M17 3l3 3-3 3M4 11V9a3 3 0 0 1 3-3h13M7 21l-3-3 3-3m13-2v2a3 3 0 0 1-3 3H4',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 9a7 7 0 0 1 14 0',
  arrow: 'M5 12h14m-5-5 5 5-5 5',
  shield: 'M12 3 5 6v5c0 4.500 3 8 7 10 4-2 7-5.500 7-10V6l-7-3Z',
  info: 'M12 8h.01M11 12h1v5h1M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z',
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 20, ...rest }: { name: IconName; size?: number } & Omit<SVGProps<SVGSVGElement>, 'name'>) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...rest}
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
