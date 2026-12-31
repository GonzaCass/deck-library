// README screenshots from two `tools/preview_ui.py` servers: `node scripts/capture.mjs es=PORT:TOKEN en=PORT:TOKEN`
import { chromium } from '@playwright/test'
const SECTIONS = { home: 0, library: 1, ports: 2, updates: 3, sync: 4, requests: 6, settings: 7 }
const browser = await chromium.launch()
await Promise.all(process.argv.slice(2).map(async (arg) => {
  const [lang, port, token] = arg.split(/[=:]/)
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } })
  const shot = async (name) => { await page.waitForTimeout(1200); await page.screenshot({ path: `../assets/screenshots/${lang}/${name}.png` }) }
  await page.goto(`http://127.0.0.1:${port}/?port=${port}&token=${token}`)
  const nav = page.locator('aside.deck-sidebar nav').getByRole('button')
  await nav.first().waitFor()
  for (const [name, index] of Object.entries(SECTIONS)) {
    await nav.nth(index).click()
    if (name === 'ports') {
      await page.getByRole('button', { name: /^(Todos|All)$/ }).click()
      await page.waitForTimeout(9000)
    }
    await shot(name)
  }
  await page.locator('.advanced-grid').getByRole('button').last().click()
  await shot('tools')
  // The sample PS5 of `preview_ui.py --ps5`.
  await nav.nth(5).click()
  const tab = (index) => page.locator('.ps5-page > .segment-group button').nth(index)
  const run = async (name) => { await page.getByRole('button', { name }).last().click() }
  await run(/^(Buscar|Search|Find)$/)
  await page.locator('.tool-checks').waitFor({ timeout: 60000 })
  await page.locator('.tool-checks input').nth(0).check()
  await page.locator('.tool-checks input').nth(1).check()
  await page.waitForTimeout(5000)
  await shot('ps5-games')
  await tab(2).click()
  await run(/^(Buscar partidas|Find saves)$/)
  await page.locator('.tool-pills').waitFor({ timeout: 60000 })
  await page.locator('.tool-checks input').nth(1).check()
  await run(/^(Copiar las marcadas|Copy the selected ones)$/)
  await page.getByText(/^(Copia al día|The copy is up to date)$/).first().waitFor({ timeout: 60000 })
  await page.waitForTimeout(4000)
  await page.locator('.tool-checks input').nth(0).check()
  await shot('ps5-saves')
  await tab(3).click()
  await run(/^(Ver qué hay para instalar|See what can be installed)$/)
  await page.locator('.tool-pills').waitFor({ timeout: 60000 })
  await page.locator('.tool-pills button').nth(2).click()
  await page.waitForTimeout(6000)
  await shot('ps5-install')
  await tab(4).click()
  await run(/^(Buscar actualizaciones|Check for updates)$/)
  await page.getByText(/^(Al día|Up to date)$/).first().waitFor({ timeout: 90000 })
  await page.waitForTimeout(4000)
  await shot('ps5-updates')
  await page.getByRole('button', { name: /^(Ver cambios|View changes)$/ }).nth(2).click()
  await shot('notes')
  await page.keyboard.press('Escape')
  await nav.nth(0).click()
  await page.getByRole('button', { name: /^(Ver detalles|Details)$/ }).first().click()
  await shot('game')
}))
await browser.close()
