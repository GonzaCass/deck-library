// README screenshots from two `tools/preview_ui.py` servers: `node scripts/capture.mjs es=PORT:TOKEN en=PORT:TOKEN`
import { chromium } from '@playwright/test'
const SECTIONS = { home: 0, library: 1, ports: 2, updates: 3, sync: 4, requests: 5, settings: 6 }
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
  await nav.nth(0).click()
  await page.getByRole('button', { name: /^(Ver detalles|Details)$/ }).first().click()
  await shot('game')
}))
await browser.close()
