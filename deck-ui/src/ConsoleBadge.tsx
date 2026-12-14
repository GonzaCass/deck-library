import React from 'react';

export interface PlatformMeta {
  key: string;
  label: string;
  color: string;
}

export function normalizePlatformKey(platform: string): string {
  const low = (platform || '').trim().toLowerCase();
  if (low.includes('switch 2') || low === 'switch2' || low === 'ns2') return 'switch2';
  if (low.includes('switch')) return 'switch';
  if (low.includes('wiicompiled')) return 'wiicompiled';
  if (low.includes('wii u') || low === 'wiiu') return 'wiiu';
  if (low === 'wii') return 'wii';
  if (low.includes('gamecube') || low === 'gcn' || low === 'gc') return 'gamecube';
  if (low.includes('64') || low === 'n64') return 'n64';
  if (low.includes('3ds')) return '3ds';
  if (low.includes('nds') || low.includes('nintendo ds') || low === 'ds') return 'nds';
  if (low.includes('game boy advance') || low === 'gba') return 'gba';
  if (low.includes('game boy') || low === 'gb' || low === 'gbc') return 'gb';
  if (low.includes('super nintendo') || low === 'snes' || low === 'sfc') return 'snes';
  if (low === 'nes' || low.includes('famicom')) return 'nes';
  if (low.includes('playstation 5') || low === 'ps5') return 'ps5';
  if (low.includes('playstation 4') || low === 'ps4') return 'ps4';
  if (low.includes('playstation 3') || low === 'ps3') return 'ps3';
  if (low.includes('playstation 2') || low === 'ps2') return 'ps2';
  if (low.includes('vita')) return 'vita';
  if (low.includes('psp') || low.includes('portable')) return 'psp';
  if (low.includes('playstation') || low === 'psx' || low === 'ps1') return 'ps1';
  if (low.includes('xbox series') || low === 'xboxseries') return 'xboxseries';
  if (low.includes('xbox one') || low === 'xboxone') return 'xboxone';
  if (low.includes('xbox 360') || low === 'xbox360' || low === 'x360') return 'xbox360';
  if (low.includes('xbox')) return 'xbox';
  if (low.includes('dreamcast')) return 'dreamcast';
  if (low.includes('sega') || low.includes('mega drive') || low.includes('genesis')) return 'sega';
  if (low.includes('minecraft')) return 'minecraft';
  if (low.includes('steam')) return 'steam';
  if (low.includes('arcade') || low.includes('mame') || low.includes('neogeo')) return 'arcade';
  if (low.includes('windows')) return 'windows';
  if (low.includes('linux')) return 'linux';
  if (low.includes('android')) return 'android';
  if (low.includes('mac')) return 'macos';
  return 'pc';
}

export const PLATFORM_ACCENTS: Record<string, string> = {
  switch2: '#e60012',
  switch: '#e60012',
  wiicompiled: '#0ea5e9',
  wiiu: '#009ac7',
  wii: '#38bdf8',
  gamecube: '#7c3aed',
  n64: '#f59e0b',
  '3ds': '#ef4444',
  nds: '#94a3b8',
  gba: '#6366f1',
  gb: '#84cc16',
  snes: '#a855f7',
  nes: '#dc2626',
  ps5: '#3b82f6',
  ps4: '#2563eb',
  ps3: '#60a5fa',
  ps2: '#3b82f6',
  ps1: '#64748b',
  psp: '#475569',
  vita: '#2563eb',
  xboxseries: '#107c10',
  xboxone: '#16a34a',
  xbox360: '#22c55e',
  xbox: '#15803d',
  dreamcast: '#f97316',
  sega: '#2563eb',
  minecraft: '#22c55e',
  steam: '#38bdf8',
  arcade: '#ec4899',
  windows: '#0ea5e9',
  linux: '#f59e0b',
  android: '#22c55e',
  macos: '#94a3b8',
  pc: '#22d3ee',
};

export function platformAccent(platform: string, fallback?: string): string {
  if (fallback) return fallback;
  const key = normalizePlatformKey(platform);
  return PLATFORM_ACCENTS[key] || '#22d3ee';
}

/** Crisp authentic console / brand vector mark (no noisy full-word pills). */
export const ConsoleIcon = React.memo(function ConsoleIcon({
  platform,
  size = 18,
}: {
  platform: string;
  size?: number;
}) {
  const key = normalizePlatformKey(platform);

  switch (key) {
    case 'switch2':
      return (
        <svg width={size * 1.45} height={size} viewBox="0 0 32 22" fill="none" aria-hidden="true">
          {/* Left Joy-Con */}
          <path d="M7.5 2H4.8C3.25 2 2 3.25 2 4.8v12.4C2 18.75 3.25 20 4.8 20h2.7c.55 0 1-.45 1-1V3c0-.55-.45-1-1-1Z" stroke="currentColor" strokeWidth="1.9" />
          <circle cx="5.2" cy="7.2" r="1.5" fill="currentColor" />
          {/* Right Joy-Con */}
          <path d="M11.8 2h2.6c1.55 0 2.8 1.25 2.8 2.8v12.4c0 1.55-1.25 2.8-2.8 2.8h-2.6c-.55 0-1-.45-1-1V3c0-.55.45-1 1-1Z" fill="currentColor" />
          <circle cx="14" cy="13.2" r="1.5" fill="#0b0f1b" />
          {/* Bold Switch 2 numeral */}
          <path d="M21 7.6c0-2.1 1.6-3.6 3.9-3.6 2.2 0 3.7 1.3 3.7 3.2 0 1.6-.8 2.7-2.6 4.1l-2.3 1.8h5.1v2.9H19.8v-2.4l4-3.2c1.2-.9 1.6-1.5 1.6-2.3 0-.8-.6-1.3-1.4-1.3-.9 0-1.5.6-1.6 1.5L21 7.6Z" fill="currentColor" />
        </svg>
      );

    case 'switch':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <path d="M9 2.5H6C4.07 2.5 2.5 4.07 2.5 6v10c0 1.93 1.57 3.5 3.5 3.5h3c.55 0 1-.45 1-1v-15c0-.55-.45-1-1-1Z" stroke="currentColor" strokeWidth="2" />
          <circle cx="6.2" cy="7.8" r="1.6" fill="currentColor" />
          <path d="M13 2.5h3c1.93 0 3.5 1.57 3.5 3.5v10c0 1.93-1.57 3.5-3.5 3.5h-3c-.55 0-1-.45-1-1v-15c0-.55.45-1 1-1Z" fill="currentColor" />
          <circle cx="15.8" cy="13.6" r="1.6" fill="#0b0f1b" />
        </svg>
      );

    case 'ps1':
    case 'ps2':
    case 'ps3':
    case 'ps4':
    case 'ps5':
    case 'psp':
    case 'vita': {
      const tag =
        key === 'ps1' ? 'PS' :
        key === 'ps2' ? 'PS2' :
        key === 'ps3' ? 'PS3' :
        key === 'ps4' ? 'PS4' :
        key === 'ps5' ? 'PS5' :
        key === 'psp' ? 'PSP' : 'VITA';
      return (
        <svg width={size * 1.65} height={size} viewBox="0 0 36 22" fill="none" aria-hidden="true">
          {/* PlayStation geometric P/S glyph */}
          <path d="M7.5 4.2v12.8M7.5 4.2l4.8 1.6c1.6.5 1.6 2.9 0 3.4l-4.8 1.5M3.2 13.8c-1.8.6-1.8 2 .4 2.4l3.9.6M11.8 12.6l3.9 1.3c1.6.5 1.6 1.9-.4 2.3l-3.5.6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          <text x="26.5" y="15.2" textAnchor="middle" fill="currentColor" fontSize="9.2" fontWeight="900" fontFamily="var(--font-display)" letterSpacing="-0.4">
            {tag}
          </text>
        </svg>
      );
    }

    case 'xbox':
    case 'xbox360':
    case 'xboxone':
    case 'xboxseries': {
      const sub = key === 'xbox360' ? '360' : key === 'xboxseries' ? 'X|S' : key === 'xboxone' ? 'ONE' : '';
      return (
        <svg width={sub ? size * 1.55 : size} height={size} viewBox={sub ? '0 0 34 22' : '0 0 22 22'} fill="none" aria-hidden="true">
          <circle cx="11" cy="11" r="8.2" stroke="currentColor" strokeWidth="1.8" />
          <path d="M5.6 5.8c3.4 2.2 7.2 5.9 10.8 10.4M16.4 5.8c-3.4 2.2-7.2 5.9-10.8 10.4" stroke="currentColor" strokeWidth="1.85" strokeLinecap="round" />
          {sub && (
            <text x="27.2" y="14.5" textAnchor="middle" fill="currentColor" fontSize="7.6" fontWeight="900" fontFamily="var(--font-display)" letterSpacing="-0.3">
              {sub}
            </text>
          )}
        </svg>
      );
    }

    case 'n64':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          {/* Iconic N64 3D N emblem */}
          <path d="M4 17V5l5 3v9l-5-3Z" fill="#22c55e" />
          <path d="M13 5l5-2v12l-5 2V5Z" fill="#ef4444" />
          <path d="M4 5l5-2 9 12-5 2L4 5Z" fill="#facc15" />
          <path d="M9 8l4 5.5V17l-4-5.5V8Z" fill="#3b82f6" />
        </svg>
      );

    case 'gamecube':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <polygon points="11,2.5 18.5,6.8 18.5,15.2 11,19.5 3.5,15.2 3.5,6.8" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
          <path d="M11 2.5V11m0 0 7.5-4.2M11 11 3.5 6.8" stroke="currentColor" strokeWidth="1.5" />
          <polygon points="11,7.5 14.3,9.4 14.3,13.2 11,15.1 7.7,13.2 7.7,9.4" fill="currentColor" opacity="0.35" />
        </svg>
      );

    case 'wii':
    case 'wiicompiled':
      return (
        <svg width={size * 1.4} height={size} viewBox="0 0 30 22" fill="none" aria-hidden="true">
          <text x="15" y="15.5" textAnchor="middle" fill="currentColor" fontSize="12.5" fontWeight="800" fontFamily="var(--font-display)" letterSpacing="-0.5">
            Wii
          </text>
        </svg>
      );

    case 'wiiu':
      return (
        <svg width={size * 1.65} height={size} viewBox="0 0 36 22" fill="none" aria-hidden="true">
          <text x="12" y="15.2" textAnchor="middle" fill="currentColor" fontSize="11.5" fontWeight="800" fontFamily="var(--font-display)" letterSpacing="-0.4">
            Wii
          </text>
          <rect x="23" y="4.5" width="10.5" height="13" rx="3.2" fill="currentColor" />
          <text x="28.2" y="14.5" textAnchor="middle" fill="#08101c" fontSize="9.5" fontWeight="900" fontFamily="var(--font-display)">
            U
          </text>
        </svg>
      );

    case 'snes':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <circle cx="8" cy="7.5" r="2.7" fill="#3b82f6" />
          <circle cx="14.5" cy="7.5" r="2.7" fill="#22c55e" />
          <circle cx="7.5" cy="14" r="2.7" fill="#facc15" />
          <circle cx="14" cy="14" r="2.7" fill="#ef4444" />
        </svg>
      );

    case 'nes':
      return (
        <svg width={size * 1.4} height={size} viewBox="0 0 30 22" fill="none" aria-hidden="true">
          <rect x="2" y="4.5" width="26" height="13" rx="3" stroke="currentColor" strokeWidth="1.7" />
          <text x="15" y="14.3" textAnchor="middle" fill="currentColor" fontSize="9" fontWeight="900" fontFamily="var(--font-display)">
            NES
          </text>
        </svg>
      );

    case 'gba':
    case 'gb':
      return (
        <svg width={size * 1.4} height={size} viewBox="0 0 30 22" fill="none" aria-hidden="true">
          <rect x="2.5" y="5" width="25" height="12" rx="4.5" stroke="currentColor" strokeWidth="1.7" />
          <rect x="9.5" y="7.5" width="11" height="7" rx="1.2" fill="currentColor" opacity="0.32" />
          <path d="M6.5 9.5v3M5 11h3" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
          <circle cx="23.5" cy="10" r="1.1" fill="currentColor" />
          <circle cx="25.2" cy="12" r="1.1" fill="currentColor" />
        </svg>
      );

    case 'nds':
    case '3ds':
      return (
        <svg width={size * 1.45} height={size} viewBox="0 0 32 22" fill="none" aria-hidden="true">
          <rect x="3" y="4" width="9" height="7.5" rx="1.5" stroke="currentColor" strokeWidth="1.6" />
          <rect x="9.5" y="10.5" width="9" height="7.5" rx="1.5" fill="currentColor" />
          <text x="25.5" y="14.5" textAnchor="middle" fill="currentColor" fontSize="8.2" fontWeight="900" fontFamily="var(--font-display)">
            {key === '3ds' ? '3DS' : 'DS'}
          </text>
        </svg>
      );

    case 'dreamcast':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <path d="M11 11.8c-1.1 0-1.9-.8-1.9-1.9 0-1.8 1.5-3 3.4-3 2.7 0 4.6 2.1 4.6 4.7 0 3.4-2.9 6-6.2 6-4 0-6.9-3.1-6.9-7 0-3.2 2-5.9 5-6.8" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" />
        </svg>
      );

    case 'steam':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <circle cx="11" cy="11" r="8.5" stroke="currentColor" strokeWidth="1.7" />
          <circle cx="14.2" cy="8.4" r="2.6" stroke="currentColor" strokeWidth="1.6" />
          <circle cx="14.2" cy="8.4" r="1" fill="currentColor" />
          <circle cx="8.2" cy="14" r="2.2" stroke="currentColor" strokeWidth="1.5" />
          <path d="M12.2 10.2 9.8 12.6M3.2 11.6l3.2 1.4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      );

    case 'minecraft':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <rect x="3" y="3" width="16" height="16" rx="2.5" stroke="currentColor" strokeWidth="1.7" />
          <rect x="6" y="6.5" width="3.5" height="3.5" fill="currentColor" />
          <rect x="12.5" y="6.5" width="3.5" height="3.5" fill="currentColor" />
          <path d="M9.5 10h3v2.5h1.5V16h-1.8v-1.8H9.8V16H8v-3.5h1.5V10Z" fill="currentColor" />
        </svg>
      );

    case 'windows':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <rect x="3.5" y="3.5" width="6.8" height="6.8" rx="1" fill="currentColor" />
          <rect x="11.7" y="3.5" width="6.8" height="6.8" rx="1" fill="currentColor" />
          <rect x="3.5" y="11.7" width="6.8" height="6.8" rx="1" fill="currentColor" />
          <rect x="11.7" y="11.7" width="6.8" height="6.8" rx="1" fill="currentColor" />
        </svg>
      );

    case 'arcade':
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <circle cx="11" cy="7" r="3.4" fill="currentColor" />
          <path d="M11 10.4V16M6.5 16h9M5 18.5h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        </svg>
      );

    default:
      return (
        <svg width={size} height={size} viewBox="0 0 22 22" fill="none" aria-hidden="true">
          <rect x="2.5" y="4" width="17" height="11.5" rx="2" stroke="currentColor" strokeWidth="1.7" />
          <path d="M8 18.5h6M11 15.5v3" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
        </svg>
      );
  }
});

/** Compact glass console badge for covers (icon-only, clean tooltip on hover). */
export const CoverConsoleBadge = React.memo(function CoverConsoleBadge({
  platform,
}: {
  platform: string;
}) {
  const accent = platformAccent(platform);
  return (
    <span
      className="cover-console-badge"
      style={{ ['--badge-accent' as string]: accent }}
      title={platform}
      aria-label={platform}
    >
      <ConsoleIcon platform={platform} size={15} />
    </span>
  );
});
