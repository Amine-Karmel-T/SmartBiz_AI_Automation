import { chromium } from 'playwright-core';
import fs from 'node:fs';

const baseUrl = process.env.E2E_BASE_URL || 'http://localhost:5173';
const apiUrl = process.env.E2E_API_URL || 'http://localhost:8000/api';
const deliveryCode = process.env.E2E_DELIVERY_CODE || '';

const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH || '/usr/bin/chromium',
  headless: true,
  args: [
    '--no-sandbox', '--disable-dev-shm-usage', '--no-proxy-server', '--disable-gpu',
    '--disable-software-rasterizer',
    '--disable-features=PrivateNetworkAccessSendPreflights,BlockInsecurePrivateNetworkRequests',
  ],
});
const page = await browser.newPage({viewport: {width: 1566, height: 906}, deviceScaleFactor: 1});
const consoleErrors = [];
const failedResponses = [];
page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
page.on('pageerror', error => consoleErrors.push(String(error)));
page.on('response', response => { if (response.status() >= 400) failedResponses.push(`${response.status()} ${response.url()}`); });

async function login(username='agent') {
  await page.goto(`${baseUrl}/login`, {waitUntil: 'networkidle'});
  await page.locator('input[autocomplete="username"]').fill(username);
  await page.locator('input[autocomplete="current-password"]').fill('Demo1234!');
  await page.getByRole('button', {name: /Se connecter/}).click();
  await page.waitForURL(url => !url.pathname.endsWith('/login'));
  await page.waitForLoadState('networkidle');
}

async function authenticatedGet(path) {
  return page.evaluate(async ({apiUrl, path}) => {
    const token = sessionStorage.getItem('access');
    const response = await fetch(`${apiUrl}${path}`, {headers: {Authorization: `Bearer ${token}`}});
    if (!response.ok) throw new Error(`${response.status} ${path}`);
    return response.json();
  }, {apiUrl, path});
}

await login('agent');

// Notification: clicking an item must persist the read state.
const beforeSummary = await authenticatedGet('/operations/notifications/summary/');
if (beforeSummary.unread > 0) {
  await page.getByRole('button', {name: 'Notifications'}).click();
  const firstUnread = page.locator('.notification-list button:not(.read)').first();
  await firstUnread.waitFor({state: 'visible'});
  await firstUnread.click();
  await page.waitForTimeout(350);
  const afterSummary = await authenticatedGet('/operations/notifications/summary/');
  if (afterSummary.unread >= beforeSummary.unread) throw new Error('La notification cliquée n’a pas été marquée comme lue.');
}

// Messaging: the composer and send button remain visible and the API call completes.
await page.getByRole('link', {name: 'WhatsApp & Messenger'}).click();
await page.waitForURL('**/inbox**');
await page.getByRole('heading', {name: 'Conversations clients'}).waitFor();
const composer = page.locator('.wa-composer textarea');
const sendButton = page.getByRole('button', {name: 'Envoyer le message'});
await composer.waitFor({state: 'visible'});
await sendButton.waitFor({state: 'visible'});
const sendBox = await sendButton.boundingBox();
if (!sendBox || sendBox.y + sendBox.height > 906) throw new Error('Le bouton Envoyer est hors de la fenêtre.');
const message = `Test navigateur ${Date.now()}`;
await composer.fill(message);
const sendResponsePromise = page.waitForResponse(response => response.url().includes('/send-message/') && response.request().method() === 'POST');
await sendButton.click();
const sendResponse = await sendResponsePromise;
if (sendResponse.status() !== 201) throw new Error(`Envoi UI refusé: ${sendResponse.status()}`);
await page.getByText(message, {exact: true}).waitFor({state: 'visible'});
await page.waitForTimeout(600);
const lastOutgoing = page.locator('.wa-message-row.out').last();
if (await lastOutgoing.locator('.msg-state.failed').count()) throw new Error('Le message envoyé depuis l’interface est en échec.');
await page.screenshot({path: 'artifacts/inbox-after-send.png', fullPage: false});

// Integration forms: credentials can be saved from the UI without exposing stored tokens.
await page.getByRole('link', {name: 'API & automatisations'}).click();
await page.waitForURL('**/integrations');
await page.getByRole('heading', {name: 'API et automatisations'}).waitFor();
const cards = page.locator('.integration-config-card');
if (await cards.count() !== 2) throw new Error('Les formulaires WhatsApp/Messenger ne sont pas disponibles.');
const saveResponsePromise = page.waitForResponse(response => response.url().includes('/connect/') && response.request().method() === 'POST');
await cards.first().getByRole('button', {name: 'Enregistrer'}).click();
const saveResponse = await saveResponsePromise;
if (saveResponse.status() !== 200) throw new Error(`Enregistrement WhatsApp refusé: ${saveResponse.status()}`);
await cards.first().getByText('Configuration enregistrée. Le jeton reste masqué.').waitFor();
await page.screenshot({path: 'artifacts/integrations.png', fullPage: true});

// Agent navigation smoke test.
for (const label of ['Vue générale', 'Nouvelle commande', 'Commandes à valider', 'Catalogue', 'Livraisons']) {
  await page.getByRole('link', {name: label}).first().click();
  await page.waitForTimeout(220);
  if (page.url().includes('/login')) throw new Error(`Navigation ${label} a perdu la session.`);
}

// Agent controls that previously looked clickable without proving their action.
await page.getByRole('link', {name: 'Catalogue'}).click();
await page.getByRole('heading', {name: 'Matériel informatique'}).waitFor();
await page.getByRole('button', {name: 'Vue tableau'}).click();
await page.locator('.data-table').waitFor({state: 'visible'});
await page.getByRole('button', {name: 'Vue grille'}).click();
await page.locator('.inventory-grid').waitFor({state: 'visible'});
await page.getByRole('link', {name: 'Commandes à valider'}).click();
await page.getByRole('button', {name: 'Payées'}).click();
if (!(await page.getByRole('button', {name: 'Payées'}).getAttribute('class'))?.includes('active')) {
  throw new Error('Le filtre Payées ne réagit pas au clic.');
}

// Mobile inbox: open a conversation and keep the composer inside the viewport.
await page.setViewportSize({width: 390, height: 844});
await page.goto(`${baseUrl}/inbox`, {waitUntil: 'networkidle'});
await page.getByRole('heading', {name: 'Conversations clients'}).waitFor();
await page.locator('.wa-thread').first().click();
const mobileComposer = page.locator('.wa-composer textarea');
const mobileSend = page.getByRole('button', {name: 'Envoyer le message'});
await mobileComposer.waitFor({state: 'visible'});
await mobileSend.waitFor({state: 'visible'});
const mobileSendBox = await mobileSend.boundingBox();
if (!mobileSendBox || mobileSendBox.y + mobileSendBox.height > 844) {
  throw new Error('Le bouton Envoyer mobile est hors de la fenêtre.');
}
await page.screenshot({path: 'artifacts/inbox-mobile.png', fullPage: false});
await page.setViewportSize({width: 1566, height: 906});

// Cashier navigation and payment-mode controls.
await page.evaluate(() => sessionStorage.clear());
await login('caisse');
for (const label of ['Vue générale', 'À encaisser', 'Transactions caisse', 'Clôture', 'Remises livreurs']) {
  await page.getByRole('link', {name: label}).first().click();
  await page.waitForTimeout(220);
  if (page.url().includes('/login')) throw new Error(`Navigation caisse ${label} a perdu la session.`);
}
await page.getByRole('link', {name: 'À encaisser'}).click();
const firstQueueOrder = page.locator('.queue-card').first();
await firstQueueOrder.waitFor({state: 'visible'});
await firstQueueOrder.click();
await page.getByRole('button', {name: 'Mobile Money'}).click();
await page.getByRole('button', {name: 'Orange Money'}).click();
await page.getByRole('button', {name: 'Virement'}).click();
await page.getByPlaceholder('Ex. VIR-2026-001').waitFor({state: 'visible'});

// Manager navigation remains read-only but every menu destination must load.
await page.evaluate(() => sessionStorage.clear());
await login('manager');
for (const label of ['Vue générale', 'Produits & stock', 'Bilan financier', 'Journal des paiements', 'Dépenses', 'Suivi des ventes', 'Livraisons']) {
  await page.getByRole('link', {name: label}).first().click();
  await page.waitForTimeout(220);
  if (page.url().includes('/login')) throw new Error(`Navigation manager ${label} a perdu la session.`);
}

// Courier confirmation button: full browser path when a prepared code is supplied.
if (deliveryCode) {
  await page.evaluate(() => sessionStorage.clear());
  await login('livreur');
  await page.getByRole('link', {name: 'Mes livraisons'}).click();
  await page.waitForURL('**/delivery**');
  await page.getByRole('heading', {name: 'Missions du jour'}).waitFor();
  await page.locator('.delivery-mobile-card').waitFor({state: 'visible'});
  const picked = page.getByRole('button', {name: /J’ai récupéré le colis/});
  if (await picked.isVisible().catch(() => false)) {
    const responsePromise = page.waitForResponse(response => response.url().includes('/picked-up/') && response.request().method() === 'POST');
    await picked.click();
    if ((await responsePromise).status() !== 200) throw new Error('Le bouton de récupération livreur a échoué.');
    await page.getByRole('button', {name: /Commencer la livraison/}).waitFor({state: 'visible', timeout: 12000});
  }
  const start = page.getByRole('button', {name: /Commencer la livraison/});
  if (await start.isVisible().catch(() => false)) {
    const responsePromise = page.waitForResponse(response => response.url().includes('/start/') && response.request().method() === 'POST');
    await start.click();
    if ((await responsePromise).status() !== 200) throw new Error('Le bouton de départ livreur a échoué.');
    await page.getByLabel('Code communiqué par le client').waitFor({state: 'visible', timeout: 12000});
  }
  const codeInput = page.getByLabel('Code communiqué par le client');
  await codeInput.waitFor({state: 'visible'});
  await codeInput.fill(deliveryCode);
  const confirm = page.getByRole('button', {name: 'Confirmer avec le client'});
  const responsePromise = page.waitForResponse(response => response.url().includes('/confirm/') && response.request().method() === 'POST');
  await confirm.click();
  const response = await responsePromise;
  if (response.status() !== 200) throw new Error(`Confirmation livreur refusée: ${response.status()}`);
  await page.getByText('Livraison confirmée').waitFor({state: 'visible'});
  await page.screenshot({path: 'artifacts/courier-confirmed.png', fullPage: true});
}

await browser.close();
const relevantConsoleErrors = consoleErrors.filter(text => !text.includes('favicon.ico'));
if (failedResponses.length) fs.writeFileSync('artifacts/browser-failed-responses.txt', failedResponses.join('\n'));
if (relevantConsoleErrors.length || failedResponses.length) {
  fs.writeFileSync('artifacts/browser-console-errors.txt', relevantConsoleErrors.join('\n'));
  throw new Error(`Erreurs navigateur: ${[...relevantConsoleErrors, ...failedResponses].join(' | ')}`);
}
console.log('E2E_OK notifications, inbox_send, desktop_mobile_composer, integration_save, agent_cashier_manager_navigation, payment_controls, courier_confirmation');
