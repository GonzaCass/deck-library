// Draws the Deck Library icon and Steam artwork: `node scripts/render-art.mjs` from deck-ui.
// Before changing the drawing, add the current assets/steam hashes to previous-defaults.json so
// existing shortcuts get the new images (see docs/ARTWORK.md).
import { chromium } from '@playwright/test'
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const out = (name) => path.join(ROOT, name)

const gradient = (id, from, to) =>
  `<linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="100" y1="80" x2="420" y2="440"><stop stop-color="${from}"/><stop offset="1" stop-color="${to}"/></linearGradient>`
const MARK_DEFS = gradient('accent', '#38b6ff', '#7a4dff') + gradient('paper', '#ffffff', '#e3e9f7')
const MARK = `<circle cx="198" cy="256" r="94" fill="url(#accent)"/>
<g fill="url(#paper)"><g stroke="url(#paper)" stroke-width="14" stroke-linejoin="round"><path d="M205 125.2L205 67.1A189 189 0 0 1 344.6 136.7L298.3 171.7A131 131 0 0 0 205 125.2Z"/><path d="M298.3 340.3L344.6 375.3A189 189 0 0 1 205 444.9L205 386.8A131 131 0 0 0 298.3 340.3Z"/></g>
<rect x="312" y="200" width="28" height="112" rx="7"/><rect x="350" y="200" width="28" height="112" rx="7"/></g>
<rect x="392" y="199" width="28" height="112" rx="7" fill="url(#accent)" transform="rotate(-14 406 255)"/>`
const svg = (body, defs = '', size = 'width="512" height="512"', box = '0 0 512 512') =>
  `<svg xmlns="http://www.w3.org/2000/svg" ${size} viewBox="${box}"><defs>${MARK_DEFS}${defs}</defs>${body}</svg>`

const icon = svg(`<rect width="512" height="512" rx="116" fill="url(#tile)"/>\n${MARK}`, gradient('tile', '#1b2233', '#0d111b'))
writeFileSync(out('assets/icon.svg'), icon + '\n')

const font = (name) => readFileSync(out(`assets/fonts/${name}`)).toString('base64')
const mark = (h) => svg(MARK, '', `height="${h}" style="display:block"`, '92 48 352 416')
const page = (w, h, body, background = '') => `<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:SG;src:url(data:font/woff2;base64,${font('SpaceGrotesk-latin.woff2')});font-weight:300 700}
*{margin:0;box-sizing:border-box}body{width:${w}px;height:${h}px;overflow:hidden;font-family:SG;color:#fff;${background}}
.c{position:absolute;inset:0;display:flex;align-items:center;justify-content:center}.w{font-weight:700;letter-spacing:-.02em;white-space:nowrap;line-height:1}.w span{font-weight:400;color:#cfd8ee}
</style>${body}`
const sky = 'background:radial-gradient(90% 110% at 12% 8%,#1d4f8a 0,transparent 60%),radial-gradient(90% 120% at 95% 95%,#4b2f9c 0,transparent 62%),#0d111b;'
// Large, faint copies of the half ring behind the artwork.
const rings = (w, h) => {
  const ring = (x, y, r, a) => `<path d="M${x} ${y - r}A${r} ${r} 0 0 1 ${x} ${y + r}" stroke="#fff" stroke-opacity="${a}" stroke-width="${r * 0.34}" fill="none"/>`
  const m = Math.max(w, h)
  return `<svg style="position:absolute;inset:0" width="${w}" height="${h}">${ring(w * 0.62, h * 0.5, m * 0.42, 0.035)}${ring(-m * 0.02, h * 0.95, m * 0.24, 0.04)}</svg>`
}
const word = (px) => `<div class="w" style="font-size:${px}px">Deck <span>Library</span></div>`

const jobs = [
  ['assets/icon.png', 512, 512, page(512, 512, icon)],
  ['assets/brand.png', 512, 512, page(512, 512, svg(MARK))],
  ['assets/steam/logo.png', 1712, 452, page(1712, 452, `<div class="c" style="gap:64px">${mark(400)}${word(210)}</div>`)],
  ['assets/steam/portrait.png', 600, 900, page(600, 900, `${rings(600, 900)}<div class="c" style="flex-direction:column;gap:64px">${mark(330)}${word(82)}</div>`, sky)],
  ['assets/steam/banner.png', 920, 430, page(920, 430, `${rings(920, 430)}<div class="c" style="gap:36px">${mark(190)}${word(94)}</div>`, sky)],
  ['assets/steam/hero.png', 1920, 620, page(1920, 620, rings(1920, 620), sky)],
]
const browser = await chromium.launch()
for (const [name, width, height, html] of jobs) {
  const tab = await browser.newPage({ viewport: { width, height } })
  await tab.setContent(html)
  await tab.evaluate(() => document.fonts.ready)
  await tab.screenshot({ path: out(name), omitBackground: true })
  await tab.close()
  console.log(name)
}
await browser.close()
for (const copy of ['assets/steam/icon.png', 'deck-ui/public/app-icon.png', 'deck-ui/src-tauri/icons/icon.png']) copyFileSync(out('assets/icon.png'), out(copy))
