/** Full local HTTPS qualification. Synthetic issuer/content; never a live-model approval. */
import {chromium} from '../../apps/web/node_modules/playwright/index.mjs';
import {mkdir, writeFile} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';

const root = fileURLToPath(new URL('../../', import.meta.url));
const origin = process.env.CAMPUS_QUALIFICATION_URL || 'https://localhost:3441';
assert(['localhost', '127.0.0.1'].includes(new URL(origin).hostname), 'Qualification is local only');
const output = new URL('../../docs/pilot/results/campus/', import.meta.url);
await mkdir(output, {recursive: true});
const browser = await chromium.launch({channel: process.env.PILOT_BROWSER_CHANNEL || 'chrome', headless: true, args: ['--host-resolver-rules=MAP issuer 127.0.0.1', '--no-proxy-server']});
const evidence = {mode: 'local-synthetic-qualification', live_model_tested: false, checks: [], trajectories: []};

async function signIn(identity) {
 const context = await browser.newContext({baseURL: origin, ignoreHTTPSErrors: true, reducedMotion: 'reduce', viewport: {width: 1440, height: 1000}});
 const page = await context.newPage();
 await page.goto('/');
 await page.getByRole('link', {name: 'Sign in', exact: true}).click();
 await page.getByRole('heading', {name: 'Local test identity provider'}).waitFor();
 await page.getByLabel('Test identity').selectOption(identity);
 await page.getByRole('button', {name: 'Continue with test identity'}).click();
 await page.waitForURL(origin + '/');
 await page.getByLabel('Your message', {exact: true}).waitFor();
 const me = await (await context.request.get('/api/auth/me')).json();
 return {context, page, me};
}

async function send(who, text) {
 await who.page.getByLabel('Your message', {exact: true}).fill(text);
 const result = who.page.waitForResponse(r => /\/api\/sessions\/[^/]+\/messages$/.test(r.url()) && r.request().method() === 'POST');
 await who.page.getByRole('button', {name: 'Send', exact: true}).click();
 const response = await result;
 assert.equal(response.status(), 200, await response.text());
 const body = await response.json();
 await who.page.locator('.message.assistant').last().getByText(body.text, {exact: true}).waitFor();
 evidence.trajectories.push(body);
 return body;
}

try {
 const anon = await browser.newContext({baseURL: origin, ignoreHTTPSErrors: true});
 assert.equal((await anon.request.get('/api/account/sessions')).status(), 401);
 await anon.close();
 const alice = await signIn('alice');
 const health = await (await alice.context.request.get('/api/health')).json();
 assert.equal(health.provider, 'scripted');
 assert.equal(health.agent_mode, 'grounded');
 evidence.health = health;
 const login = (await alice.context.cookies()).find(c => c.name === '__Host-techspot');
 assert(login?.secure && login.httpOnly && login.sameSite === 'Lax');
 evidence.checks.push('HTTPS OIDC authorization-code/PKCE sign-in and secure cookie');
 const first = await send(alice, 'How do students access the demo-campus Wi-Fi practice network?');
 assert.equal(first.action, 'ANSWER');
 assert(first.grounding.length && first.sources.every(s => s.is_synthetic));
 await alice.page.locator('.message.assistant').last().getByText('Supporting passages', {exact: true}).click();
 await alice.page.locator('.citation-evidence blockquote').first().waitFor();
 const sid = await alice.page.evaluate(key => localStorage.getItem(key), `techspot.pilot.session.${alice.me.user_id}`);
 assert((await (await alice.context.request.get('/api/account/sessions')).json()).some(s => s.id === sid));
 await alice.page.getByRole('navigation', {name: 'Conversation history'}).getByText('How do students access the demo-campus Wi-Fi practice network?', {exact: true}).first().waitFor();
 const source = await alice.context.newPage();
 await source.goto(first.sources[0].href);
 await source.getByRole('main').getByRole('heading', {level: 1}).waitFor();
 assert.match(await source.getByRole('main').innerText(), /fictional guide/i);
 await source.close();
 await alice.page.screenshot({path: fileURLToPath(new URL('grounded-desktop.png', output)), fullPage: true});
 evidence.checks.push('Informational answer, visible exact support, authenticated source page and saved history');
 assert.equal((await alice.context.request.get('/api/guides/wifi-staff')).status(), 404);
 const bob = await signIn('bob');
 assert.equal((await bob.context.request.get('/api/guides/wifi-staff')).status(), 200);
 assert.equal((await bob.context.request.get(`/api/sessions/${sid}`)).status(), 404);
 await bob.context.close();
 evidence.checks.push('Student/staff source separation and cross-user conversation isolation');
 await alice.page.getByRole('button', {name: 'New conversation', exact: true}).click();
 const procedure = await send(alice, 'My demo-campus Wi-Fi stopped working on Windows and reports a demo credential error.');
 assert.equal(procedure.sources[0].id, 'wifi-win');
 assert(procedure.steps.length && procedure.grounding.length);
 const waiting = await send(alice, "I haven't tried it.");
 assert.equal(waiting.state.failures, 0);
 assert.equal(waiting.state.active_guide, 'wifi-win');
 const draft = await send(alice, 'I want a person');
 assert.match(draft.ticket.draft, /not submitted/);
 await alice.page.getByLabel('Ticket draft', {exact: true}).fill('Synthetic qualification: Wi-Fi remains unresolved; no check attempted.');
 await alice.page.getByRole('button', {name: 'Save draft', exact: true}).click();
 await alice.page.getByText('Draft saved with privacy filtering.', {exact: true}).waitFor();
 await alice.page.reload();
 await alice.page.getByLabel('Ticket draft', {exact: true}).waitFor();
 assert.equal(await alice.page.getByLabel('Ticket draft', {exact: true}).inputValue(), 'Synthetic qualification: Wi-Fi remains unresolved; no check attempted.');
 evidence.checks.push('Reviewed procedure, untried-step semantics, editable unsubmitted handoff and refresh');
 await alice.page.setViewportSize({width: 390, height: 844});
 const close = alice.page.getByRole('button', {name: 'Close history', exact: true});
 if (await close.isVisible()) await close.click();
 await alice.page.getByLabel('Ticket draft', {exact: true}).scrollIntoViewIfNeeded();
 assert(await alice.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
 await alice.page.screenshot({path: fileURLToPath(new URL('grounded-mobile.png', output)), fullPage: false});
 evidence.checks.push('390px mobile layout without horizontal overflow');
 const current = await alice.page.evaluate(key => localStorage.getItem(key), `techspot.pilot.session.${alice.me.user_id}`);
 await alice.page.getByRole('button', {name: 'Delete conversation', exact: true}).click();
 await alice.page.getByRole('button', {name: 'Delete', exact: true}).click();
 await alice.page.getByRole('heading', {name: 'What’s getting in your way?'}).waitFor();
 assert.equal((await alice.context.request.get(`/api/sessions/${current}`)).status(), 404);
 evidence.checks.push('Complete owned deletion through the restricted database runtime role');
 if (process.env.CAMPUS_EVAL_CA_FILE) {
  const result = spawnSync(root + '.venv/bin/python', [root + 'scripts/pilot/campus_eval.py', '--url', origin, '--ca-file', process.env.CAMPUS_EVAL_CA_FILE, '--output', fileURLToPath(new URL('evaluation/', output))], {
   cwd: root, env: {...process.env, PILOT_EVAL_SESSION: login.value}, encoding: 'utf8', timeout: 180000,
  });
  assert.equal(result.status, 0, result.stderr);
  evidence.evaluation = JSON.parse(result.stdout.trim());
  assert.equal(evidence.evaluation.mechanical_passes, evidence.evaluation.cases, 'Campus evaluation cases failed');
 }
 await alice.page.getByRole('button', {name: 'Options', exact: true}).click();
 await alice.page.getByRole('button', {name: 'Sign out', exact: true}).click();
 await alice.page.getByRole('link', {name: 'Sign in', exact: true}).waitFor();
 assert.equal((await alice.context.request.get('/api/auth/me')).status(), 401);
 evidence.checks.push('Logout invalidates the server session');
 evidence.passed = true;
} catch (error) {
 evidence.passed = false; evidence.error = String(error); throw error;
} finally {
 await writeFile(new URL('results.json', output), JSON.stringify(evidence, null, 2) + '\n');
 await browser.close();
}
