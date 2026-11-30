# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: validation-api.spec.js >> API-VAL-01: API cart rejects negative quantity without changing the cart
- Location: tests\e2e\validation-api.spec.js:33:3

# Error details

```
Error: {"items":[{"productId":"p012","name":"Рюкзак городской TrekPack 25L","price":15900,"img":"/assets/p012.svg","stock":11,"qty":-2}]}

expect(received).toBe(expected) // Object.is equality

Expected: 400
Received: 200
```

```
Error: expect(received).toEqual(expected) // deep equality

- Expected  -  1
+ Received  + 10

- Array []
+ Array [
+   Object {
+     "img": "/assets/p012.svg",
+     "name": "Рюкзак городской TrekPack 25L",
+     "price": 15900,
+     "productId": "p012",
+     "qty": -2,
+     "stock": 11,
+   },
+ ]
```

# Test source

```ts
  1   | // Practice 10: API input validation through Playwright APIRequestContext.
  2   | // These tests intentionally do not create a browser page. They use only the
  3   | // isolated test server from playwright.config.js, never localhost:3000.
  4   | const { test, expect } = require('@playwright/test');
  5   | const { randomUUID } = require('node:crypto');
  6   | 
  7   | const PRODUCT_ID = 'p012';
  8   | const address = 'г. Алматы, ул. Практика 10, дом 1';
  9   | const phone = '+7 700 000 10 10';
  10  | 
  11  | test.beforeEach(async ({ request, baseURL }) => {
  12  |   const target = new URL(baseURL);
  13  |   expect(['localhost', '127.0.0.1', '[::1]']).toContain(target.hostname);
  14  |   expect(target.port, 'API tests must never mutate the user application on port 3000').not.toBe('3000');
  15  |   expect(target.port).not.toBe('');
  16  |   const response = await request.post('/api/register', {
  17  |     data: {
  18  |       email: `practice10-api-${randomUUID()}@test.kz`,
  19  |       password: 'Practice10-pass',
  20  |       name: 'API Практика 10',
  21  |       phone
  22  |     }
  23  |   });
  24  |   expect(response.status()).toBe(200);
  25  | });
  26  | 
  27  | for (const [id, label, qty] of [
  28  |   ['01', 'negative', -2],
  29  |   ['02', 'fractional', 1.5],
  30  |   ['03', 'nonnumeric', 'invalid'],
  31  |   ['04', 'null', null]
  32  | ]) {
  33  |   test(`API-VAL-${id}: API cart rejects ${label} quantity without changing the cart`, async ({ request }) => {
  34  |     const response = await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty } });
  35  |     expect.soft(response.status(), await response.text()).toBe(400);
  36  |     const cart = await request.get('/api/cart');
> 37  |     expect((await cart.json()).items).toEqual([]);
      |                                       ^ Error: expect(received).toEqual(expected) // deep equality
  38  |   });
  39  | }
  40  | 
  41  | test('API-VAL-05: API cart update rejects fractional quantity and preserves the original item', async ({ request }) => {
  42  |   expect((await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } })).status()).toBe(200);
  43  |   const response = await request.put(`/api/cart/${PRODUCT_ID}`, { data: { qty: 1.5 } });
  44  |   expect.soft(response.status(), await response.text()).toBe(400);
  45  |   const cart = await request.get('/api/cart');
  46  |   expect((await cart.json()).items[0].qty).toBe(1);
  47  | });
  48  | 
  49  | test('API-VAL-06: API rejects a negative-quantity order and cannot increase inventory', async ({ request }) => {
  50  |   const before = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  51  |   const add = await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: -2 } });
  52  |   expect.soft(add.status(), await add.text()).toBe(400);
  53  |   const response = await request.post('/api/orders', { data: { address, phone, payment: 'ewallet' } });
  54  |   expect.soft(response.status(), await response.text()).toBe(400);
  55  |   const after = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  56  |   expect.soft(after.stock, 'Rejected input must not add units to inventory').toBe(before.stock);
  57  |   const orders = await request.get('/api/orders');
  58  |   expect((await orders.json()).orders).toEqual([]);
  59  | });
  60  | 
  61  | test('API-VAL-07: API checkout rejects an unknown payment method and retains cart and stock', async ({ request }) => {
  62  |   const before = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  63  |   expect((await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } })).status()).toBe(200);
  64  |   const response = await request.post('/api/orders', { data: { address, phone, payment: 'unsupported-payment' } });
  65  |   expect.soft(response.status(), await response.text()).toBe(400);
  66  |   const after = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  67  |   expect.soft(after.stock).toBe(before.stock);
  68  |   expect((await (await request.get('/api/cart')).json()).items).toHaveLength(1);
  69  | });
  70  | 
  71  | test('API-VAL-08: API checkout rejects impossible and expired card expiry dates', async ({ request }) => {
  72  |   expect((await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } })).status()).toBe(200);
  73  |   for (const cardExpiry of ['99/99', '01/20']) {
  74  |     const response = await request.post('/api/orders', {
  75  |       data: { address, phone, payment: 'card', cardNumber: '4532015112830366', cardExpiry, cardCvv: '123' }
  76  |     });
  77  |     expect.soft(response.status(), `${cardExpiry}: ${await response.text()}`).toBe(400);
  78  |     // Restore a cart item after the baseline defect accepts the first order,
  79  |     // allowing both invalid partitions to be observed in one isolated test.
  80  |     const cart = (await (await request.get('/api/cart')).json()).items;
  81  |     if (!cart.length) await request.post('/api/cart', { data: { productId: PRODUCT_ID, qty: 1 } });
  82  |   }
  83  |   expect((await (await request.get('/api/orders')).json()).orders).toEqual([]);
  84  | });
  85  | 
  86  | test('API-VAL-09: API administrator cannot create a product with negative stock', async ({ request }) => {
  87  |   expect((await request.post('/api/login', { data: { email: 'admin@shopkz.kz', password: 'admin123' } })).status()).toBe(200);
  88  |   const response = await request.post('/api/admin/products', {
  89  |     data: { name: 'Practice 10 temporary invalid product', category: 'Электроника', price: 100, stock: -1, img: '/assets/fallback.svg', desc: '' }
  90  |   });
  91  |   const body = await response.json();
  92  |   try {
  93  |     expect(response.status(), JSON.stringify(body)).toBe(400);
  94  |   } finally {
  95  |     if (body.id) expect((await request.delete(`/api/admin/products/${body.id}`)).status()).toBe(200);
  96  |   }
  97  | });
  98  | 
  99  | test('API-VAL-10: API administrator rejects a nonnumeric price and preserves the product', async ({ request }) => {
  100 |   expect((await request.post('/api/login', { data: { email: 'admin@shopkz.kz', password: 'admin123' } })).status()).toBe(200);
  101 |   const before = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  102 |   const response = await request.put(`/api/admin/products/${PRODUCT_ID}`, {
  103 |     data: { name: before.name, category: before.category, price: 'invalid', stock: before.stock, img: before.img, desc: before.desc }
  104 |   });
  105 |   expect.soft(response.status(), await response.text()).toBe(400);
  106 |   const after = (await (await request.get(`/api/products/${PRODUCT_ID}`)).json()).product;
  107 |   expect(after).toEqual(before);
  108 | });
  109 | 
```