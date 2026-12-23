import { spawn, type ChildProcess } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));

export type Bridge = { url: string; port: number; token: string; stop: () => void };

/**
 * Use an already running demo bridge (DECK_BRIDGE="port:token") or start one:
 *   python3 app.py bridge --demo --static deck-ui/dist
 * with a throwaway HOME and data folder, so the user's library is never touched.
 */
export async function startBridge(): Promise<Bridge> {
  const given = process.env.DECK_BRIDGE;
  if (given) {
    const [port, token] = given.split(':');
    return { url: `http://127.0.0.1:${port}/?port=${port}&token=${token}`, port: Number(port), token, stop: () => {} };
  }
  const repo = path.resolve(here, '..', '..');
  const home = mkdtempSync(path.join(tmpdir(), 'deck-ui-e2e-'));
  const child: ChildProcess = spawn(process.env.PYTHON ?? 'python3', [
    'app.py', 'bridge', '--demo', '--data-dir', path.join(home, 'state'), '--static', path.join(repo, 'deck-ui', 'dist'),
  ], { cwd: repo, env: { ...process.env, HOME: home, PYTHONDONTWRITEBYTECODE: '1', DECK_LIBRARY_LANG: 'es' }, stdio: ['ignore', 'pipe', 'inherit'] });
  const line = await new Promise<string>((resolve, reject) => {
    let buffer = '';
    child.stdout!.on('data', (chunk) => {
      buffer += chunk.toString();
      const end = buffer.indexOf('\n');
      if (end >= 0) resolve(buffer.slice(0, end));
    });
    child.on('exit', (code) => reject(new Error(`bridge exited (${code})`)));
  });
  const { port, token } = JSON.parse(line);
  return {
    url: `http://127.0.0.1:${port}/?port=${port}&token=${token}`, port, token,
    stop: () => { child.kill(); rmSync(home, { recursive: true, force: true }); },
  };
}
