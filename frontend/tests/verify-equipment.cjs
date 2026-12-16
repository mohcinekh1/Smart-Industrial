// Recette locale facultative. Définir PLAYWRIGHT_MODULE_PATH et CHROME_EXECUTABLE si nécessaire.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const out = process.env.SIIP_QA_05B_DIR || path.resolve(__dirname, '../../outputs/frontend-05b');
const base = process.env.SIIP_FRONTEND_URL || 'http://127.0.0.1:5173';
const checks = [];
const errors = [];
const check = (name, condition) => { assert.ok(condition, name); checks.push(name); };

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_EXECUTABLE ||
    'C:/Program Files/Google/Chrome/Application/chrome.exe' });
  try {
    const context = await browser.newContext({ viewport: { width: 1368, height: 1149 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    await page.goto(base + '/dashboard', { waitUntil: 'networkidle' });
    await page.getByRole('link', { name: 'Équipements', exact: true }).click();
    check('navigation depuis le Dashboard', page.url().endsWith('/equipment'));
    await page.getByRole('heading', { name: 'Équipements solaires' }).waitFor();
    check('fil d’Ariane et titre', await page.getByRole('heading', { name: 'Équipements solaires' }).isVisible());
    await page.waitForFunction(() => document.title === 'Équipements solaires · SIIP');
    check('titre de page', await page.title() === 'Équipements solaires · SIIP');
    check('provenance DEMO', await page.getByText('Données DEMO', { exact: true }).isVisible());
    check('deux équipements', await page.locator('.equipment-row').count() === 2);
    check('absence de débordement desktop', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(out, 'equipements-desktop.png'), fullPage: true });
    await page.getByText('Compteur AC du site', { exact: true }).click();
    check('détail du compteur', await page.getByText('Puissance active moyenne au compteur.').isVisible());
    await page.locator('.equipment-rows').getByText('Station météo', { exact: true }).click();
    check('détail météo', await page.getByText('Température de l’air.').isVisible());
    const search = page.getByRole('searchbox', { name: 'Rechercher un équipement' });
    await search.fill('température');
    check('recherche par mesure', await page.locator('.equipment-row').count() === 1 && await page.locator('.equipment-rows').getByText('Station météo', { exact: true }).isVisible());
    await search.fill('introuvable');
    check('état sans résultat', await page.getByText('Aucun équipement trouvé').isVisible());
    await page.getByRole('button', { name: 'Effacer la recherche' }).click();
    check('réinitialisation recherche', await page.locator('.equipment-row').count() === 2);
    check('état actuel non inventé', await page.getByText(/L’état en temps réel, la configuration et la commande/).isVisible());
    check('domaine éolien en préparation', await page.locator('select[aria-label="Domaine"] option[value="wind"]').isDisabled());
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload({ waitUntil: 'networkidle' });
    check('absence de débordement mobile 390', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(out, 'equipements-mobile.png'), fullPage: true });
    await page.getByRole('button', { name: 'Ouvrir le menu' }).click();
    check('menu mobile accessible', await page.getByRole('dialog', { name: 'Navigation' }).isVisible());
    await page.getByRole('dialog', { name: 'Navigation' }).getByRole('link', { name: 'Dashboard', exact: true }).click();
    await page.getByRole('heading', { name: 'Dashboard solaire' }).waitFor();
    check('retour mobile au Dashboard', await page.getByRole('heading', { name: 'Dashboard solaire' }).isVisible());
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto(base + '/equipment', { waitUntil: 'networkidle' });
    check('absence de débordement mobile 320', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (errors.length) console.error('Erreurs navigateur :', errors);
    check('aucune erreur navigateur', errors.length === 0);
    fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify({ date: '2026-12-03',
      tool: 'Playwright + Chrome local', desktop: '1368×1149', mobile: ['390×844', '320×800'], checks, errors }, null, 2) + '\n');
    console.log(JSON.stringify({ checks: checks.length, errors }, null, 2));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
