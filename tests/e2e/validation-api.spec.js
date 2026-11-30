// Practice 10: API input validation through Playwright APIRequestContext.
// These tests intentionally do not create a browser page. They use only the
// isolated test server from playwright.config.js, never localhost:3000.
const { test, expect } = require('@playwright/test');
const { randomUUID } = require('node:crypto');

const PRODUCT_ID = 'p012';
const address = 'г. Алматы, ул. Практика 10, дом 1';
const phone = '+7 700 000 10 10';

test.beforeEach(async ({ request, baseURL }) => {
  const target = new URL(baseURL);
  expect(['localhost', '127.0.0.1', '[::1]']).toContain(target.hostname);
  expect(target.port, 'API tests must never mutate the user application on port 3000').not.toBe('3000');
  expect(target.port).not.toBe('');
  const response = await request.post('/api/register', {
    data: {
      email: `practice10-api-${randomUUID()}@test.kz`,
      password: 'Practice10-pass',
      name: 'API Практика 10',
      phone
    }
  });
  expect(response.status()).toBe(200);
});

for (const [id, label, qty] of [
  ['01', 'negative', -2],
  ['02', 'fractional', 1.5],
  ['03', 'nonnumeric', 'invalid'],
  ['04', 'null', null]
]) {
  test(`API-VAL-${id}: API cart rejects ${label} quantity without changing the cart`, async ({ request }) => {
    const response = await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty } });
    expect.soft(response.status(), await response.text()).toBe(400);
    const cart = await request.get('/api/cart');
    expect((await cart.json()).items).toEqual([]);
  });
}

test('API-VAL-05: API cart update rejects fractional quantity and preserves the original item', async ({ request }) => {
  expect((await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } })).status()).toBe(200);
  const response = await request.put(`/api/cart/${PRODUCT_ID}`, { data: { qty: 1.5 } });
  expect.soft(response.status(), await response.text()).toBe(400);
  const cart = await request.get('/api/cart');
  expect((await cart.json()).items[0].qty).toBe(1);
});

test('API-VAL-06: API rejects a negative-quantity order and cannot increase inventory', async ({ request }) => {
  const before = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  const add = await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: -2 } });
  expect.soft(add.status(), await add.text()).toBe(400);
  const response = await request.post('/api/orders', { data: { address, phone, payment: 'ewallet' } });
  expect.soft(response.status(), await response.text()).toBe(400);
  const after = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  expect.soft(after.stock, 'Rejected input must not add units to inventory').toBe(before.stock);
  const orders = await request.get('/api/orders');
  expect((await orders.json()).orders).toEqual([]);
});

test('API-VAL-07: API checkout rejects an unknown payment method and retains cart and stock', async ({ request }) => {
  const before = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  expect((await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } })).status()).toBe(200);
  const response = await request.post('/api/orders', { data: { address, phone, payment: 'unsupported-payment' } });
  expect.soft(response.status(), await response.text()).toBe(400);
  const after = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  expect.soft(after.stock).toBe(before.stock);
  expect((await (await request.get('/api/cart')).json()).items).toHaveLength(1);
});

test('API-VAL-08: API checkout rejects impossible and expired card expiry dates', async ({ request }) => {
  expect((await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } })).status()).toBe(200);
  for (const cardExpiry of ['99/99', '01/20']) {
    const response = await request.post('/api/orders', {
      data: { address, phone, payment: 'card', cardNumber: '4532015112830366', cardExpiry, cardCvv: '123' }
    });
    expect.soft(response.status(), `${cardExpiry}: ${await response.text()}`).toBe(400);
    // Restore a cart item after the baseline defect accepts the first order,
    // allowing both invalid partitions to be observed in one isolated test.
    const cart = (await (await request.get('/api/cart')).json()).items;
    if (!cart.length) await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } });
  }
  expect((await (await request.get('/api/orders')).json()).orders).toEqual([]);
});

test('API-VAL-09: API administrator cannot create a product with negative stock', async ({ request }) => {
  expect((await request.post('/api/login', { data: { email: 'admin@shopkz.kz', password: 'admin123' } })).status()).toBe(200);
  const response = await request.post('/api/admin/products', {
    data: { name: 'Practice 10 temporary invalid product', category: 'Электроника', price: 100, stock: -1, img: '/assets/fallback.svg', desc: '' }
  });
  const body = await response.json();
  try {
    expect(response.status(), JSON.stringify(body)).toBe(400);
  } finally {
    if (body.id) expect((await request.delete(`/api/admin/products/${body.id}`)).status()).toBe(200);
  }
});

test('API-VAL-10: API administrator rejects a nonnumeric price and preserves the product', async ({ request }) => {
  expect((await request.post('/api/login', { data: { email: 'admin@shopkz.kz', password: 'admin123' } })).status()).toBe(200);
  const before = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  const response = await request.put(`/api/admin/products/${PRODUCT_ID}`, {
    data: { name: before.name, category: before.category, price: 'invalid', stock: before.stock, img: before.img, desc: before.desc }
  });
  expect.soft(response.status(), await response.text()).toBe(400);
  const after = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  expect(after).toEqual(before);
});

test('API-VAL-11: API cart preserves default quantity, inventory clamp and zero-removal behavior', async ({ request }) => {
  const product = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  const added = await request.post('/api/cart', { data: { productId: PRODUCT_ID } });
  expect(added.status()).toBe(200);
  expect((await added.json()).items[0].qty).toBe(1);
  const clamped = await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: product.stock + 1 } });
  expect(clamped.status()).toBe(200);
  expect((await clamped.json()).items[0].qty).toBe(product.stock);
  const removed = await request.put(`/api/cart/${PRODUCT_ID}`, { data: { qty: 0 } });
  expect(removed.status()).toBe(200);
  expect((await removed.json()).items).toEqual([]);
  expect((await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product.stock).toBe(product.stock);
});

test('API-VAL-12: API cart rejects zero additions and missing or negative update quantities', async ({ request }) => {
  const zero = await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 0 } });
  expect(zero.status()).toBe(400);
  expect((await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } })).status()).toBe(200);
  for (const data of [{}, { qty: -1 }]) {
    const response = await request.put(`/api/cart/${PRODUCT_ID}`, { data });
    expect(response.status(), await response.text()).toBe(400);
  }
  expect((await (await request.get('/api/cart')).json()).items[0].qty).toBe(1);
});
