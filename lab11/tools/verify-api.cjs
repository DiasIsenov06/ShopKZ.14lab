'use strict';
// Independent functional validation of the exact routes used by Locust.
// This is deliberately NOT a load generator or a performance measurement.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const http = require('node:http');
const path = require('node:path');
const request = require('supertest');
const bcrypt = require('bcryptjs');

const lab = path.resolve(__dirname, '..');
const project = path.dirname(lab);
const stamp = new Date().toISOString().replace(/[-:.]/g, '');
const runtime = path.join(lab, 'runtime', `api-verify-${stamp}`);
const logs = path.join(lab, 'logs');
fs.mkdirSync(runtime, { recursive: true });
fs.mkdirSync(logs, { recursive: true });
const resultPath = path.join(logs, 'api-functional-verification.json');
if (fs.existsSync(resultPath)) throw new Error('Refusing to overwrite existing API verification evidence');
const databasePath = path.join(runtime, 'test.sqlite');
const before = userDatabaseHashes();
const checks = [];
const result = {
  kind: 'functional_smoke_only',
  started_utc: new Date().toISOString(),
  database: databasePath,
  load_test: false,
  checks,
  user_database_before: before,
};
let db;
let server;

function userDatabaseHashes() {
  return Object.fromEntries(fs.readdirSync(project)
    .filter(name => /^shopkz\.db(?:-|$)/.test(name) && fs.statSync(path.join(project, name)).isFile())
    .sort()
    .map(name => [name, crypto.createHash('sha256').update(fs.readFileSync(path.join(project, name))).digest('hex')]));
}

async function check(id, name, action) {
  const item = { id, name, passed: false };
  checks.push(item);
  try {
    const evidence = await action();
    item.passed = true;
    if (evidence !== undefined) item.evidence = evidence;
    console.log(`PASS ${id} ${name}`);
  } catch (error) {
    item.error = error.stack || String(error);
    throw error;
  }
}

function json(response) {
  assert.equal(response.status, 200);
  assert.match(response.headers['content-type'], /application\/json/);
  assert.equal(typeof response.body, 'object');
  assert.ok(response.body && !Array.isArray(response.body));
  assert.ok(!Object.hasOwn(response.body, 'error'), JSON.stringify(response.body));
  return response.body;
}

async function main() {
  process.env.SHOPKZ_DB_PATH = databasePath;
  process.env.SESSION_SECRET = `lab11-api-functional-${stamp}`;
  db = require('../../db');
  await check('API-01', 'SQLite uses the explicitly selected fresh test database', () => {
    const databaseList = db.pragma('database_list');
    const actual = databaseList.find(row => row.name === 'main');
    assert.equal(fs.realpathSync(actual.file), fs.realpathSync(databasePath));
    assert.ok(path.relative(path.join(lab, 'runtime'), fs.realpathSync(actual.file)).startsWith('api-verify-'));
    return { databaseList, journal_mode: db.pragma('journal_mode', { simple: true }) };
  });

  // Account hashes are generated before HTTP assertions. These credentials are
  // disposable fixture values, identical to the main Lab 11 seed convention.
  const accounts = [1, 2].map(index => ({
    email: `lab11-${String(index).padStart(4, '0')}@load.local`,
    password: 'Lab11Only-2026!',
  }));
  const passwordHash = bcrypt.hashSync(accounts[0].password, 10);
  const insert = db.prepare("INSERT INTO users (email,password,name,phone,address,role) VALUES (?,?,?,'','','customer')");
  for (const [index, account] of accounts.entries()) insert.run(account.email, passwordHash, `Lab11 API ${index + 1}`);
  const stockBefore = db.prepare('SELECT id,stock FROM products ORDER BY id').all();
  const ordersBefore = db.prepare('SELECT COUNT(*) n FROM orders').get().n;
  assert.equal(ordersBefore, 0);
  const expectedProduct = db.prepare('SELECT id,name,price,stock FROM products WHERE id=?').get('p001');
  assert.ok(expectedProduct);
  result.accounts = accounts.map(account => account.email);
  result.products_before = stockBefore.length;

  const app = require('../../server');
  server = http.createServer(app);
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  result.listener = { host: '127.0.0.1', port: server.address().port };
  const client = request(server);
  const agentA = request.agent(server);
  const agentB = request.agent(server);

  await check('API-02', 'Home contains real ShopKZ HTML', async () => {
    const response = await client.get('/');
    assert.equal(response.status, 200);
    assert.match(response.headers['content-type'], /text\/html/);
    assert.match(response.text, /ShopKZ/);
    return { status: response.status, content_type: response.headers['content-type'] };
  });
  await check('API-03', 'Catalog has the expected 12 valid products', async () => {
    const products = json(await client.get('/api/products')).products;
    assert.ok(Array.isArray(products));
    assert.equal(products.length, 12);
    assert.equal(products.length, stockBefore.length);
    for (const product of products) {
      assert.equal(typeof product.id, 'string');
      assert.equal(typeof product.name, 'string');
      assert.ok(Number.isSafeInteger(product.price) && product.price > 0);
      assert.ok(Number.isSafeInteger(product.stock) && product.stock >= 0);
      assert.equal(typeof product.avgRating, 'number');
    }
    return { product_count: products.length };
  });
  await check('API-04', 'AirBeat search is relevant and includes p001', async () => {
    const products = json(await client.get('/api/products').query({ search: 'AirBeat' })).products;
    assert.ok(Array.isArray(products) && products.length > 0);
    assert.ok(products.every(product => product.name.toLowerCase().includes('airbeat')));
    assert.ok(products.some(product => product.id === 'p001'));
    return { product_ids: products.map(product => product.id) };
  });
  await check('API-05', 'Product detail matches SQLite identity price and stock', async () => {
    const body = json(await client.get('/api/products/p001'));
    for (const key of ['id', 'name', 'price', 'stock']) assert.equal(body.product[key], expectedProduct[key]);
    assert.ok(Array.isArray(body.reviews));
    return { product: expectedProduct, review_count: body.reviews.length };
  });
  await check('API-06', 'Agent A authenticates as account A', async () => {
    const user = json(await agentA.post('/api/login').send(accounts[0])).user;
    assert.equal(user.email, accounts[0].email);
    assert.equal(user.role, 'customer');
    return { email: user.email, role: user.role };
  });
  await check('API-07', 'Agent B authenticates as independent account B', async () => {
    const user = json(await agentB.post('/api/login').send(accounts[1])).user;
    assert.equal(user.email, accounts[1].email);
    assert.equal(user.role, 'customer');
    assert.notEqual(user.email, accounts[0].email);
    return { email: user.email, role: user.role };
  });
  await check('API-08', 'Agent A adds one p001 item to its own cart', async () => {
    const items = json(await agentA.post('/api/cart').send({ productId: 'p001', qty: 1 })).items;
    assert.equal(items.length, 1);
    assert.equal(items[0].productId, 'p001');
    assert.equal(items[0].qty, 1);
    assert.equal(items[0].price, expectedProduct.price);
    return { productId: items[0].productId, qty: items[0].qty };
  });
  await check('API-09', 'Agent B cart stays empty while A cart contains an item', async () => {
    assert.deepEqual(json(await agentB.get('/api/cart')).items, []);
    return { items: [] };
  });
  await check('API-10', 'Agent A reads back exactly its own one-item cart', async () => {
    const items = json(await agentA.get('/api/cart')).items;
    assert.equal(items.length, 1);
    assert.equal(items[0].productId, 'p001');
    assert.equal(items[0].qty, 1);
    return { productId: items[0].productId, qty: items[0].qty };
  });
  await check('API-11', 'Agent A deletes its added item and receives an empty cart', async () => {
    assert.deepEqual(json(await agentA.delete('/api/cart/p001')).items, []);
    assert.deepEqual(json(await agentA.get('/api/cart')).items, []);
    assert.deepEqual(json(await agentB.get('/api/cart')).items, []);
    return { agentA_items: [], agentB_items: [] };
  });
  await check('API-12', 'No orders created and every product stock is unchanged', () => {
    const ordersAfter = db.prepare('SELECT COUNT(*) n FROM orders').get().n;
    const stockAfter = db.prepare('SELECT id,stock FROM products ORDER BY id').all();
    assert.equal(ordersAfter, ordersBefore);
    assert.deepEqual(stockAfter, stockBefore);
    return { orders_before: ordersBefore, orders_after: ordersAfter, product_stock_rows_unchanged: stockAfter.length };
  });
  result.passed = true;
}

main().catch(error => {
  result.passed = false;
  result.error = error.stack || String(error);
  console.error(result.error);
  process.exitCode = 1;
}).finally(async () => {
  if (server && server.listening) {
    await new Promise(resolve => {
      server.close(resolve);
      if (typeof server.closeIdleConnections === 'function') server.closeIdleConnections();
    });
  }
  if (db && db.open) db.close();
  const after = userDatabaseHashes();
  result.user_database_after = after;
  result.user_database_unchanged = JSON.stringify(before) === JSON.stringify(after);
  checks.push({ id: 'API-13', name: 'User database main WAL and SHM hashes are unchanged', passed: result.user_database_unchanged });
  if (!result.user_database_unchanged) {
    result.passed = false;
    process.exitCode = 1;
  }
  result.finished_utc = new Date().toISOString();
  result.passed_checks = checks.filter(item => item.passed).length;
  result.total_checks = checks.length;
  result.cleanup = { listener_closed: !server || !server.listening, own_database_closed: !db || !db.open, external_processes_terminated: 0 };
  fs.writeFileSync(resultPath, JSON.stringify(result, null, 2) + '\n');
  console.log(JSON.stringify({ passed: result.passed, checks: `${result.passed_checks}/${result.total_checks}`, evidence: resultPath, cleanup: result.cleanup }));
});
