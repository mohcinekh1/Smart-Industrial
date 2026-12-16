// Recette locale facultative : PLAYWRIGHT_MODULE_PATH peut cibler Playwright fourni par l'environnement.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const base = process.env.SIIP_FRONTEND_URL || 'http://127.0.0.1:5173';
const out = path.resolve(__dirname, '../../outputs/frontend-05b/visualisation-equipements');
const checks = [];
const errors = [];
const check = (name, value) => { assert.ok(value, name); checks.push(name); };

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_EXECUTABLE || 'C:/Program Files/Google/Chrome/Application/chrome.exe' });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    await page.goto(base + '/equipment', { waitUntil: 'networkidle' });
    const explorer = page.getByRole('region', { name: 'Visualiser les équipements' });
    check('galerie visible', await explorer.isVisible());
    check('cinq choix accessibles', await explorer.getByRole('group', { name: 'Types d’équipements' }).getByRole('button').count() === 5);
    for (const name of ['Panneau solaire', 'Onduleur', 'Compteur AC', 'Station météo', 'Capteur']) {
      const choice = explorer.getByRole('button', { name: new RegExp('^' + name) });
      await choice.click();
      check(name + ' sélectionné', await choice.getAttribute('aria-pressed') === 'true');
      check(name + ' détaillé', await explorer.getByRole('heading', { name, exact: true }).isVisible());
      const img = explorer.getByRole('img', { name: 'Illustration : ' + name });
      await img.waitFor();
      check(name + ' image chargée', await img.evaluate(el => el.complete && el.naturalWidth > 0));
    }
    check('illustrations distinctes de l’inventaire', await explorer.getByText(/ne confirment ni leur présence/).isVisible());
    check('référentiel historique conservé', await page.locator('.equipment-row').count() === 2);
    await explorer.getByRole('button', { name: /^Panneau solaire/ }).click();
    check('aucun débordement ordinateur', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(out, 'desktop.png'), fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth);
    check('aucun débordement mobile 390', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await explorer.getByRole('button', { name: /^Onduleur/ }).click();
    check('sélection mobile', await explorer.getByRole('heading', { name: 'Onduleur', exact: true }).isVisible());
    await page.screenshot({ path: path.join(out, 'mobile.png'), fullPage: true });
    await page.setViewportSize({ width: 320, height: 800 });
    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth);
    check('aucun débordement mobile 320', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    check('aucune erreur navigateur', errors.length === 0);
    fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify({ date: '2026-12-03', checks, errors }, null, 2) + '\n');
    console.log(JSON.stringify({ checks: checks.length, errors }, null, 2));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
