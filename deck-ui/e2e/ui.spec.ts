import { test, expect, type Page } from '@playwright/test';
import { startBridge, type Bridge } from './bridge';

const SECTIONS = ['Inicio', 'Mis juegos', 'Conseguir ports', 'Actualizaciones', 'PC', 'PS5', 'Solicitudes', 'Ajustes'];
const ADVANCED = ['Emuladores', 'EmuDeck / ES-DE', 'BIOS y partidas', 'Herramientas'];

let bridge: Bridge;
const problems: string[] = [];

test.beforeAll(async () => { bridge = await startBridge(); });
test.afterAll(() => bridge?.stop());

async function open(page: Page) {
  problems.length = 0;
  page.on('pageerror', (error) => problems.push(`pageerror: ${error.message}`));
  page.on('console', (message) => {
    if (message.type() === 'error' && !message.text().startsWith('Failed to load resource')) problems.push(`console: ${message.text()}`);
  });
  page.on('response', (response) => {
    const url = new URL(response.url());
    // A missing cover answers 404 and the card shows its monogram instead; anything else failing is a problem.
    const missingCover = response.status() === 404 && (url.pathname === '/api/port-art' || url.pathname === '/api/art');
    if (response.status() >= 400 && !missingCover) problems.push(`http ${response.status()}: ${url.pathname}`);
  });
  await page.goto(bridge.url);
  await expect(page.getByRole('complementary', { name: 'Secciones de Deck Library' })).toBeVisible();
}

const nav = (page: Page) => page.getByRole('complementary', { name: 'Secciones de Deck Library' }).locator('nav');
async function section(page: Page, name: string) {
  await nav(page).getByRole('button').filter({ has: page.getByText(name, { exact: true }) }).click();
  await page.waitForTimeout(400);
}
async function api(path: string, body?: object) {
  const response = await fetch(`http://127.0.0.1:${bridge.port}${path}`, {
    method: body ? 'POST' : 'GET', headers: { 'X-Deck-Token': bridge.token, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  return response.json();
}

test('every section opens, fits 1280×800 and raises no errors', async ({ page }) => {
  await open(page);
  const check = async (name: string, file: string) => {
    await expect(page.locator('main'), name).not.toBeEmpty();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${name} must not scroll sideways`).toBeLessThanOrEqual(1);
    await page.waitForTimeout(400);
    await page.screenshot({ path: `e2e/results/${file}.png` });
  };
  await expect(nav(page).getByRole('button')).toHaveCount(SECTIONS.length);
  for (const [i, name] of SECTIONS.entries()) {
    await section(page, name);
    await check(name, `section-${i}`);
  }
  for (const [i, name] of ADVANCED.entries()) {
    await section(page, 'Ajustes');
    await page.locator('.advanced-grid').getByRole('button', { name }).click();
    await expect(page.getByRole('heading', { level: 1, name, exact: true })).toBeVisible();
    await check(name, `advanced-${i}`);
  }
  expect(problems).toEqual([]);
});

test('library filters, search and the game page', async ({ page }) => {
  await open(page);
  await section(page, 'Mis juegos');
  const cards = page.locator('main .game-card');
  const all = await cards.count();
  expect(all).toBeGreaterThan(0);
  const kinds = page.getByRole('group', { name: 'Qué juegos mostrar' });
  await kinds.getByRole('button', { name: 'Favoritos' }).click();
  expect(await cards.count()).toBeLessThan(all);
  await kinds.getByRole('button', { name: 'Todos' }).click();
  await page.getByPlaceholder('Buscar juegos y ports…').fill('Mario Kart');
  await expect(cards.filter({ hasText: 'Mario Kart World' })).toHaveCount(1);
  await expect(cards.filter({ hasText: 'Donkey Kong Bananza' })).toHaveCount(0);
  await page.getByPlaceholder('Buscar juegos y ports…').fill('');
  await cards.filter({ hasText: 'Donkey Kong Bananza' }).first().click();
  await expect(page.locator('.detail-page').getByRole('button', { name: 'Jugar', exact: true })).toBeFocused();
  await expect(page.locator('.detail-page').getByText('En Steam', { exact: true })).toBeVisible();
  expect(problems).toEqual([]);
});

test('each section of a game opens its options and gives the focus back', async ({ page }) => {
  await open(page);
  await section(page, 'Mis juegos');
  await page.locator('main .game-card').filter({ hasText: 'Donkey Kong Bananza' }).first().click();
  const tiles = page.locator('.game-sections button');
  await expect(tiles.first()).toBeVisible();
  for (let i = 0; i < await tiles.count(); i += 1) {
    await page.keyboard.press('ArrowDown');
    await tiles.nth(i).focus();
    await page.keyboard.press('Enter');
    const dialog = page.getByRole('dialog');
    await expect(dialog.locator('.section-rows button').first()).toBeFocused();
    expect(await dialog.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(1);
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
    await expect(tiles.nth(i)).toBeFocused();
  }
  expect(problems).toEqual([]);
});

test('a search from Home finds games and ports that can be installed', async ({ page }) => {
  await open(page);
  await page.getByPlaceholder('Buscar juegos y ports…').fill('breath of the wild');
  await expect(page.getByRole('heading', { name: 'Ports para instalar' })).toBeVisible();
  await expect(page.locator('.port-card-button').first()).toBeVisible();
  expect(problems).toEqual([]);
});

test('favourites and settings are saved through the bridge', async ({ page }) => {
  await open(page);
  const before = await api('/api/state');
  const first = (before.library ?? before.games)[0];
  await api(`/api/game/${first.id}/favorite`, {});
  const after = await api('/api/state');
  expect((after.library ?? after.games)[0].favorite).toBe(!first.favorite);
  await section(page, 'Ajustes');
  await expect(page.locator('main')).toContainText('Idioma');
  expect(problems).toEqual([]);
});

test('everything can be reached with the controller', async ({ page }) => {
  await open(page);
  const active = () => nav(page).locator('button[aria-current="page"]').innerText();
  await page.keyboard.press('e');
  expect(await active()).toContain('Mis juegos');
  await page.keyboard.press('e');
  expect(await active()).toContain('Conseguir ports');
  await expect(page.locator('.port-card-button').first()).toBeVisible();
  // From the filters down to a port, open it, and back out with B.
  for (let i = 0; i < 6; i += 1) {
    await page.keyboard.press('ArrowDown');
    if (await page.evaluate(() => document.activeElement?.classList.contains('port-card-button'))) break;
  }
  expect(await page.evaluate(() => document.activeElement?.className)).toContain('port-card-button');
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Instalar', exact: true })).toBeFocused();
  await page.keyboard.press('ArrowDown');
  expect(await page.evaluate(() => Boolean(document.activeElement?.closest('[role=dialog]')))).toBe(true);
  await page.screenshot({ path: 'e2e/results/port-page.png' });
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await page.keyboard.press('Escape');
  expect(await active()).toContain('Inicio');
  expect(problems).toEqual([]);
});

test('ports: newest first, installed, console and more pages', async ({ page }) => {
  await open(page);
  await section(page, 'Conseguir ports');
  const cards = page.locator('.port-card-button');
  await expect(cards).toHaveCount(60);
  await expect(page.getByRole('button', { name: 'Novedades' })).toHaveAttribute('aria-pressed', 'true');
  await expect(cards.first()).toContainText('Nuevo');
  await page.getByRole('button', { name: /Mostrar más/ }).click();
  await expect(cards).toHaveCount(120);
  await page.getByRole('button', { name: /Todas las consolas/ }).first().click();
  await page.getByRole('listbox').getByRole('button', { name: /^Switch 2/ }).click();
  await expect(cards.first().locator('.port-platform-label')).toContainText('Switch 2');
  await page.getByRole('button', { name: 'Quitar filtros' }).click();
  await expect(cards).toHaveCount(60);
  await page.getByRole('button', { name: /^Instalados/ }).click();
  await expect(page.locator('main')).toContainText(/Instalado|Todavía no hay ports/);
  expect(problems).toEqual([]);
});

test('English has no Spanish left in the main sections', async ({ page }) => {
  await api('/api/settings', { language: 'en' });
  try {
    await page.goto(bridge.url);
    const side = page.getByRole('complementary', { name: 'Deck Library sections' }).locator('nav');
    for (const name of ['Home', 'My games', 'Get ports', 'Updates', 'PC', 'PS5', 'Requests', 'Settings']) {
      await side.getByRole('button', { name }).click();
      await page.waitForTimeout(400);
      const text = await page.locator('.deck-shell').innerText();
      expect(text, name).not.toMatch(/\b(?:juegos|carpeta|archivos|elegir|buscar|todos|libres|guardar|partidas|código)\b/i);
    }
  } finally {
    await api('/api/settings', { language: 'es' });
  }
});

test('the menu folds to its icons, still works and is remembered', async ({ page }) => {
  await open(page);
  const width = () => page.getByRole('complementary', { name: 'Secciones de Deck Library' }).evaluate((e) => e.getBoundingClientRect().width);
  const wide = await width();
  await page.getByRole('button', { name: 'Plegar el menú' }).click();
  await expect.poll(width).toBeLessThan(90);
  expect(wide).toBeGreaterThan(180);
  try {
    await nav(page).getByRole('button', { name: 'Solicitudes' }).click();
    await expect(page.getByRole('heading', { level: 1, name: 'Solicitudes' })).toBeVisible();
    await page.screenshot({ path: 'e2e/results/folded.png' });
    await page.reload();
    await expect(page.getByRole('button', { name: 'Desplegar el menú' })).toBeVisible();
  } finally {
    await api('/api/settings', { sidebar_visible: true });
  }
  expect(problems).toEqual([]);
});

test('requests: what is missing is said before sending, and signing in is offered', async ({ page }) => {
  await open(page);
  await section(page, 'Solicitudes');
  await expect(page.locator('.request-form')).toBeVisible();
  await expect(page.getByRole('button', { name: /Iniciar sesión/ }).first()).toBeVisible();
  await expect(page.getByRole('button', { name: /Recibidas/ })).toHaveCount(0);
  expect(problems).toEqual([]);
});

test('the PS5 section is a page of its own and is used with the directions', async ({ page }) => {
  await open(page);
  await section(page, 'PS5');
  const address = page.getByLabel('Dirección de la PS5');
  await expect(address).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  // A pad of its own: the arrow keys belong to the text while typing an address.
  await page.evaluate(() => {
    const pad = { connected: true, axes: [0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false })) };
    Object.assign(window, { pad });
    navigator.getGamepads = () => [pad as unknown as Gamepad];
  });
  const press = async (index: number) => {
    for (const pressed of [true, false]) {
      await page.evaluate(([i, on]) => { (window as unknown as { pad: { buttons: { pressed: boolean }[] } }).pad.buttons[i as number].pressed = on as boolean; }, [index, pressed]);
      await page.waitForTimeout(60);
    }
  };
  await page.getByRole('button', { name: 'Juegos', exact: true }).focus();
  await press(15);
  await expect(page.getByRole('button', { name: 'BIOS, claves y firmware' })).toBeFocused();
  await press(0);
  await expect(page.getByRole('button', { name: 'BIOS, claves y firmware' })).toHaveAttribute('aria-pressed', 'true');
  await press(13);
  await expect(address).toBeFocused();
  await press(13);
  await expect(page.getByRole('button', { name: 'Buscar', exact: true })).toBeFocused();
  expect(problems).toEqual([]);
});

test('every tool opens a form that fits the window', async ({ page }) => {
  test.setTimeout(90_000);
  await open(page);
  await section(page, 'Ajustes');
  await page.locator('.advanced-grid').getByRole('button', { name: 'Herramientas' }).click();
  const cards = page.locator('.tool-cards button');
  await expect(cards.first()).toBeVisible();
  const total = await cards.count();
  expect(total).toBeGreaterThan(12);
  for (let i = 0; i < total; i += 1) {
    const name = await cards.nth(i).locator('strong').innerText();
    await cards.nth(i).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog.locator('.tool-body > *').first(), name).toBeVisible({ timeout: 15_000 });
    expect(await dialog.evaluate((e) => e.scrollWidth - e.clientWidth), name).toBeLessThanOrEqual(1);
    if (i < 3) await page.screenshot({ path: `e2e/results/tool-${i}.png` });
    await page.keyboard.press('Escape');
    await expect(dialog, name).toHaveCount(0);
  }
  expect(problems).toEqual([]);
});

test('names are shown whole', async ({ page }) => {
  await open(page);
  const cut = (selector: string) => page.locator(selector).evaluateAll((all) => all.filter((e) => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 2).map((e) => e.textContent));
  await section(page, 'Conseguir ports');
  await expect(page.locator('.port-card-title').first()).toBeVisible();
  expect(await cut('.port-card-title, .port-card-name')).toEqual([]);
  await section(page, 'Mis juegos');
  expect(await cut('.card-meta strong')).toEqual([]);
  const overlaps = await page.locator('.game-card').evaluateAll((cards) => cards.filter((card) => {
    const boxes = [...card.querySelectorAll('.card-meta > *')].map((e) => e.getBoundingClientRect()).filter((r) => r.height > 0);
    return boxes.some((a, i) => boxes.slice(i + 1).some((b) => a.bottom - b.top > 1 && b.bottom - a.top > 1 && a.right - b.left > 1 && b.right - a.left > 1));
  }).map((card) => card.textContent));
  expect(overlaps).toEqual([]);
  expect(problems).toEqual([]);
});

test('updates: the notes of a version are moved with the stick and open larger', async ({ page }) => {
  const notes = Array.from({ length: 90 }, (_, i) => `• Cambio ${i + 1}`).join('\n');
  await page.addInitScript(() => {
    const pad = { connected: true, axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false })) };
    Object.assign(window, { pad });
    navigator.getGamepads = () => [pad as unknown as Gamepad];
  });
  const press = async (button: number) => {
    await page.evaluate((n) => { (window as any).pad.buttons[n].pressed = true; }, button);
    await page.waitForTimeout(60);
    await page.evaluate((n) => { (window as any).pad.buttons[n].pressed = false; }, button);
    await page.waitForTimeout(60);
  };
  const stick = async (axis: number, value: number, ms: number) => {
    await page.evaluate(([a, v]) => { (window as any).pad.axes[a] = v; }, [axis, value]);
    await page.waitForTimeout(ms);
    await page.evaluate((a) => { (window as any).pad.axes[a] = 0; }, axis);
    await page.waitForTimeout(60);
  };
  await page.route('**/api/state*', async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), updates_count: 1, updates_items: [{ id: 'u', kind: 'port', name: 'Demo', installed: 'v1', latest: 'v2', repository: 'demo/port', notes: 'Cambio 1', notes_full: notes, label: '', page: '', can_update: true }] } });
  });
  await open(page);
  await section(page, 'Actualizaciones');
  await page.locator('[data-card]').first().click();
  const dialog = page.getByRole('dialog', { name: 'Demo', exact: true });
  const box = dialog.locator('[data-scroll]');
  const top = (el = box) => el.evaluate((node) => node.scrollTop);
  await box.focus();
  await stick(1, 1, 500);
  const moved = await top();
  expect(moved).toBeGreaterThan(70);
  await expect(box).toBeFocused();
  await stick(3, 1, 400);
  expect(await top()).toBeGreaterThan(moved + 60);
  await page.screenshot({ path: 'e2e/results/notes-selected.png' });
  for (const button of [0, 2]) { // A and X
    await press(button);
    const reader = page.getByRole('dialog', { name: 'Demo v2' });
    const text = reader.locator('[data-scroll]');
    await expect(text).toBeFocused();
    expect((await text.boundingBox())!.height).toBeGreaterThan((await box.boundingBox())!.height * 1.6);
    await stick(1, 1, 400);
    expect(await top(text)).toBeGreaterThan(70);
    if (!button) await page.screenshot({ path: 'e2e/results/notes-large.png' });
    await press(1); // B goes back to the update, still selected
    await expect(reader).toBeHidden();
    await expect(box).toBeFocused();
  }
  await box.evaluate((node) => { node.scrollTop = node.scrollHeight; });
  await press(13);
  await expect(dialog.getByRole('button', { name: 'Actualizar' })).toBeFocused();
  expect(problems).toEqual([]);
});

test('updates: the card is selected, its button is reached and the frame follows', async ({ page }) => {
  const update = (n: number) => ({ id: `u${n}`, kind: 'port', name: `Demo ${n}`, installed: 'v1', latest: 'v2', repository: `demo/port${n}`, notes: 'Cambios', label: '', page: '', can_update: true });
  await page.route('**/api/state*', async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), updates_count: 4, updates_items: [1, 2, 3, 4].map(update) } });
  });
  await open(page);
  for (let i = 0; i < 3; i += 1) await page.keyboard.press('e');
  await expect(page.getByRole('heading', { level: 1, name: 'Actualizaciones' })).toBeVisible();
  const cards = page.locator('[data-card]');
  await expect(cards.first()).toBeFocused();
  await page.keyboard.press('ArrowRight');
  await expect(cards.first().getByRole('button', { name: 'Actualizar' })).toBeFocused();
  await page.keyboard.press('ArrowRight');
  await expect(cards.nth(1)).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(cards.nth(3)).toBeFocused();
  await page.waitForTimeout(500);
  const [ring, card] = [await page.locator('.focus-ring.on').boundingBox(), await cards.nth(3).boundingBox()];
  expect(Math.abs(ring!.x - card!.x) + Math.abs(ring!.y - card!.y)).toBeLessThan(12);
  await page.screenshot({ path: 'e2e/results/updates-selected.png' });
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toContainText('Demo 4');
  await page.keyboard.press('Escape');
  await expect(page.locator('[data-ghost]')).toHaveCount(0);
  await expect(cards.nth(3)).toBeFocused();
  expect(problems).toEqual([]);
});

test('a game is left at the same place, and nothing that can be clicked is out of reach', async ({ page }) => {
  await open(page);
  await page.keyboard.press('e');
  await expect(page.locator('.game-card').first()).toBeFocused();
  await page.keyboard.press('ArrowRight');
  // Past the last row nothing happens, and left of the first card is the current section of the menu.
  for (let i = 0; i < 4; i += 1) await page.keyboard.press('ArrowDown');
  expect(await page.evaluate(() => Boolean(document.activeElement?.closest('main')))).toBe(true);
  for (let i = 0; i < 9; i += 1) if (!await page.evaluate(() => document.activeElement?.closest('aside'))) await page.keyboard.press('ArrowLeft');
  expect(await page.evaluate(() => document.activeElement?.textContent)).toContain('Mis juegos');
  for (let i = 0; i < 9; i += 1) if (!await page.evaluate(() => document.activeElement?.classList.contains('game-card'))) await page.keyboard.press(i ? 'ArrowDown' : 'ArrowRight');
  const game = await page.evaluate(() => (document.activeElement as HTMLElement).dataset.game);
  expect(game).toBeTruthy();
  await page.keyboard.press('Enter');
  await expect(page.locator('.detail-page')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.locator(`[data-game="${game}"]`)).toBeFocused();
  for (const name of SECTIONS) {
    await section(page, name);
    const lost = await page.evaluate(() => [...document.querySelectorAll<HTMLElement>('main *')].filter((el) => getComputedStyle(el).cursor === 'pointer' && el.getBoundingClientRect().width
      && !el.closest('button, summary, a[href], input, select, label, [tabindex="0"]')).map((el) => el.className));
    expect(lost, name).toEqual([]);
  }
  expect(problems).toEqual([]);
});

test('a task that failed can be reported and tried again', async ({ page }) => {
  const job = { repository: 'someone/kit', name: 'Un juego', status: 'error', kind: 'update', seen: false, message: 'No se pudo preparar la versión nueva.', reason: 'profile declares sha256\nbut the file hashes to another', elapsed: 102, log: [[101, 'Preparando el juego']] };
  const sent: boolean[] = [];
  await page.route(/\/api\/jobs\?/, (route) => route.fulfill({ json: { jobs: [{ ...job, log: undefined }] } }));
  await page.route(/\/api\/job\?/, (route) => route.fulfill({ json: job }));
  await page.route(/\/api\/job\/report/, (route) => {
    const { send } = route.request().postDataJSON();
    sent.push(send);
    return route.fulfill({ json: send ? { id: 'abc12345', followed: false } : { content: '{"title":"Un juego"}' } });
  });
  await open(page);
  await page.locator('.job-pill button').first().click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText('another');
  await expect(dialog.getByRole('button', { name: 'Reintentar' })).toBeVisible();
  await dialog.getByRole('button', { name: 'Ver qué se envía' }).click();
  await expect(dialog).toContainText('{"title":"Un juego"}');
  await page.screenshot({ path: 'e2e/results/job-failed.png' });
  await dialog.getByRole('button', { name: 'Reportar el error' }).click();
  await expect(dialog).toContainText('Reporte enviado: abc12345');
  await expect(dialog.getByRole('button', { name: 'Reportar el error' })).toHaveCount(0);
  expect(sent).toEqual([false, true]);
  expect(problems).toEqual([]);
});

test('a version of a port can be chosen, and trying again keeps it', async ({ page }) => {
  page.setDefaultTimeout(6000);
  const asked: string[] = [];
  const row = (title: string, note: string, action?: string) => ({ title, note, detail: '2026-11-15', ok: action ? null : true, actions: action ? [{ id: action, label: 'Usar', tone: '', job: false, confirm: '', disabled: false }] : [] });
  const job = { name: 'Un port', status: 'error', kind: 'install', version: 'v0.1.4', seen: false, message: 'No se pudo preparar la versión elegida.', elapsed: 3, log: [] };
  let repository = '';
  await page.route(/\/api\/tool\/form/, (route) => route.fulfill({ json: { id: 'version', scope: 'port', group: 'Instalación', label: 'Elegir la versión', text: '', tone: '', intro: '', actions: [], fields: [
    { type: 'info', text: 'Una versión anterior queda fija.', tone: '' }, { type: 'rows', text: '', rows: [row('v0.1.5', 'En uso · Última'), row('v0.1.4', '', 'use:v0.1.4'), row('v0.1.3', 'Preliminar', 'use:v0.1.3')] }] } }));
  await page.route(/\/api\/tool\/run/, (route) => {
    const body = route.request().postDataJSON();
    asked.push(body.action); repository = body.target;
    return route.fulfill({ json: { message: '', job: { ...job, repository, status: 'running' } } });
  });
  await page.route(/\/api\/jobs\?/, (route) => route.fulfill({ json: { jobs: repository ? [{ ...job, repository }] : [] } }));
  await page.route(/\/api\/job\?/, (route) => route.fulfill({ json: { ...job, repository } }));
  await page.route(/\/api\/port\/install/, (route) => { asked.push(route.request().postDataJSON().version); return route.fulfill({ json: { ...job, repository } }); });
  await open(page);
  await section(page, 'Conseguir ports');
  await page.locator('main .port-card-button').first().click();
  await page.getByRole('button', { name: /Elegir la versión/ }).click();
  const dialog = page.getByRole('dialog', { name: 'Elegir la versión' });
  await expect(dialog.getByRole('button', { name: 'Usar' })).toHaveCount(2);
  await page.waitForTimeout(500);
  await page.screenshot({ path: 'e2e/results/port-version.png' });
  await dialog.getByRole('button', { name: 'Usar' }).first().click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole('button', { name: 'Reintentar' }).click();
  await expect.poll(() => asked).toEqual(['use:v0.1.4', 'v0.1.4']);
  expect(problems).toEqual([]);
});
