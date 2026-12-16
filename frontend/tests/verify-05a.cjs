// Recette visuelle locale facultative. Fournir PLAYWRIGHT_MODULE_PATH et CHROME_EXECUTABLE.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const out = process.env.SIIP_QA_05A_DIR || path.join(root, 'outputs/frontend-05a/validation-2026-12-03');
const base = process.env.SIIP_FRONTEND_URL || 'http://127.0.0.1:5173';
const checks = [];
const errors = [];
const check = (name, value) => { assert.ok(value, name); checks.push(name); };

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_EXECUTABLE ||
    'C:/Program Files/Google/Chrome/Application/chrome.exe' });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    await page.goto(base + '/dashboard', { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: 'Dashboard solaire' }).waitFor();
    await page.locator('.recharts-surface').waitFor();
    check('données et provenance DEMO affichées', await page.getByText('Données DEMO', { exact: true }).isVisible());
    check('domaine éolien en préparation', await page.locator('select[aria-label="Domaine"] option[value="wind"]').isDisabled());
    check('énergie présentée comme estimation', await page.getByText('Énergie estimée', { exact: true }).isVisible());
    check('pas de débordement desktop', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(out, 'dashboard-desktop.png'), fullPage: true });
    await page.setViewportSize({ width: 1487, height: 1058 });
    await page.screenshot({ path: path.join(out, 'dashboard-comparaison.png') });
    await page.setViewportSize({ width: 1440, height: 1000 });

    await page.getByRole('button', { name: 'Après-midi', exact: true }).click();
    check('période sélectionnée', await page.getByRole('button', { name: 'Après-midi', exact: true }).getAttribute('aria-pressed') === 'true');
    check('plage de temps modifiée', await page.getByText(/12:00–18:00/).isVisible());
    await page.getByRole('button', { name: 'Irradiance', exact: true }).click();
    check('graphique irradiation sélectionné', await page.getByText('Irradiance POA mesurée').isVisible());
    await page.getByLabel('Date', { exact: true }).selectOption('2024-10-20');
    check('date modifiée', await page.getByText(/20 octobre 2024 · 12:00/).isVisible());
    await page.getByRole('button', { name: 'Examiner les lacunes' }).click();
    check('détail des lacunes accessible', await page.getByRole('dialog', { name: 'Créneaux incomplets' }).isVisible());
    await page.keyboard.press('Escape');
    check('fermeture clavier du détail', !(await page.getByRole('dialog', { name: 'Créneaux incomplets' }).isVisible()));
    check('retour du focus après fermeture', await page.getByRole('button', { name: 'Examiner les lacunes' }).evaluate(el => el === document.activeElement));

    await page.getByRole('button', { name: 'Mode démonstration' }).click();
    const dialog = page.getByRole('dialog', { name: 'Mode démonstration' });
    check('méthode énergétique expliquée', await dialog.getByText(/Calcul de l’énergie estimée/).isVisible());
    await dialog.getByLabel('Affichage des données').selectOption('error');
    await dialog.getByRole('button', { name: 'Voir le Dashboard' }).click();
    check('état erreur distinct', await page.getByRole('heading', { name: 'Les mesures n’ont pas pu être chargées' }).isVisible());
    await page.getByRole('button', { name: 'Rétablir la démonstration' }).click();
    check('restauration des données', await page.getByRole('heading', { name: 'Production photovoltaïque' }).isVisible());
    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Exporter le CSV' }).click();
    const download = await downloadPromise;
    check('export local CSV', download.suggestedFilename().endsWith('.csv'));

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(base + '/dashboard', { waitUntil: 'networkidle' });
    await page.locator('.recharts-surface').waitFor();
    check('pas de débordement mobile 390', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    check('indication de défilement du tableau', await page.getByText(/Faites défiler le tableau/).isVisible());
    await page.screenshot({ path: path.join(out, 'dashboard-mobile.png'), fullPage: true });
    await page.getByRole('button', { name: 'Ouvrir le menu' }).click();
    check('menu mobile ouvert', await page.getByRole('dialog', { name: 'Navigation' }).isVisible());
    await page.keyboard.press('Escape');
    check('menu mobile fermé au clavier', !(await page.getByRole('dialog', { name: 'Navigation' }).isVisible()));
    await page.setViewportSize({ width: 320, height: 800 });
    await page.waitForFunction(() => document.documentElement.scrollWidth <= innerWidth, null, { timeout: 3000 });
    const overflowing = await page.evaluate(() => [...document.querySelectorAll('body *')]
      .filter(el => el.getBoundingClientRect().right > innerWidth + 1 && !el.closest('.table-scroll'))
      .map(el => ({ tag: el.tagName, className: String(el.className), right: Math.round(el.getBoundingClientRect().right) })).slice(0, 12));
    if (overflowing.length) console.error('Éléments débordants :', overflowing);
    check('pas de débordement mobile 320', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (errors.length) console.error('Erreurs navigateur :', errors);
    check('aucune erreur JavaScript', errors.length === 0);
    const report = { date: '2026-12-03', tool: 'Playwright + Chrome local',
      desktop: '1440×1000', mobile: ['390×844', '320×800'], checks, errors };
    fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify(report, null, 2) + '\n');
    console.log(JSON.stringify({ checks: checks.length, errors }, null, 2));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
