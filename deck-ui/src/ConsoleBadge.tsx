import React from 'react';
import {
  siAndroid, siApple, siLinux, siPlaystation, siPlaystation2, siPlaystation3, siPlaystation4, siPlaystation5,
  siPlaystationportable, siPlaystationvita, siRoblox, siSega, siSteam,
} from 'simple-icons';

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
  if (low.includes('roblox')) return 'roblox';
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
  roblox: '#e2231a',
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

/**
 * Real logos only where their owners publish them for this use (Simple Icons, CC0): PlayStation, Roblox, Steam, Sega, Linux,
 * Android and Apple. Nintendo and Microsoft asked Simple Icons to remove their marks, so those consoles get a clear
 * name badge in their usual colour instead of an imitation of the logo.
 */
const MARKS: Record<string, { path: string; title: string }> = {
  ps1: siPlaystation, ps2: siPlaystation2, ps3: siPlaystation3, ps4: siPlaystation4, ps5: siPlaystation5,
  psp: siPlaystationportable, vita: siPlaystationvita, roblox: siRoblox, steam: siSteam, sega: siSega, linux: siLinux, android: siAndroid, macos: siApple,
};

const PS_MODELS: Record<string, string> = { ps2: '2', ps3: '3', ps4: '4', ps5: '5', psp: 'PSP', vita: 'Vita' };

const WORDS: Record<string, string> = {
  switch2: 'Switch 2', switch: 'Switch', wii: 'Wii', wiicompiled: 'Wii', wiiu: 'Wii U', gamecube: 'GameCube', n64: 'N64',
  '3ds': '3DS', nds: 'DS', gba: 'GBA', gb: 'Game Boy', snes: 'SNES', nes: 'NES', xbox: 'Xbox', xbox360: 'Xbox 360',
  xboxone: 'Xbox One', xboxseries: 'Xbox Series', dreamcast: 'Dreamcast', minecraft: 'Minecraft', arcade: 'Arcade',
  windows: 'Windows', pc: 'PC',
};

export function consoleWord(platform: string): string {
  const key = normalizePlatformKey(platform);
  return WORDS[key] || MARKS[key]?.title || platform;
}

export const ConsoleIcon = React.memo(function ConsoleIcon({
  platform,
  size = 18,
  wordmark = false,
}: {
  platform: string;
  size?: number;
  /** Show the console name for brands without a free logo (cover badges); inline uses next to the name show a colour dot. */
  wordmark?: boolean;
}) {
  const key = normalizePlatformKey(platform);
  const mark = MARKS[key];
  if (mark) {
    // The PS2-PS5, PSP and Vita wordmarks are thin line art that cannot be read at badge size:
    // they show the PlayStation symbol with the model next to it.
    const model = PS_MODELS[key];
    const symbol = model ? siPlaystation : mark;
    return (
      <span className="console-mark-group">
        <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" className="console-mark">
          <path d={symbol.path} fill="currentColor" />
        </svg>
        {model && <span className="console-model" style={{ fontSize: Math.max(10, Math.round(size * 0.72)) }}>{model}</span>}
      </span>
    );
  }
  if (wordmark) {
    return <span className="console-word" style={{ fontSize: Math.max(10, Math.round(size * 0.72)) }}>{WORDS[key] || 'PC'}</span>;
  }
  return <span className="console-dot" aria-hidden="true" style={{ width: Math.round(size * 0.55), height: Math.round(size * 0.55), background: platformAccent(platform) }} />;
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
      <ConsoleIcon platform={platform} size={15} wordmark />
    </span>
  );
});
