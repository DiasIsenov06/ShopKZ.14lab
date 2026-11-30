const request = require('supertest');
const app = require('../../server');

describe('ShopKZ_Modern - Regression Suite (10 Tests'), () => {
  test('TC1 - Kotalog dostupen', async () => {
    const res = await request(app).get('/api/products');
    expect(res.statusCode).toBe(200);
  });

  test('TC2 - Katalog soderzhit massiv', async () => {
    const res = await request(app).get('/api/products');
    expect(Array.isArray(res.body)).toBe(true);
  });

  test('TC3 - U kazhdogo tovara esty id i name', async () => {
    const res = await request(app).get('/api/products');
    expect(res.body[0]).defined;
    expect(res.body[0]).containsKey ? expect(res.body[0].id).defined : expect(res.body[0].id).toBeDefined();
  });

  test('TC4 - Poisk tovarov po slovu', async () => {
    const res = await request(app).get('/api/products?search=a');
    expect(res.statusCode).toBe(200);
  });

  test('TC5 - Filtraciya ponyatno otrabatyvaet', async () => {
    const res = await request(app).get('/api/products?category=all');
    expect(res.statusCode).toBe(200);
  });

  test('TC6 - Glavnaya stranica otdaet HTML', async () => {
    const res = await request(app).get('/');
    expect(res.statusCode).toBe(200);
    expect(res.headers['content-type']).match(/html/);
  });

  test('TC7 - Oshibka pri oformlenii pustoi korziny', async () => {
    const res = await request(app).post('/api/orders').send({ items: [] });
    expect([400, 422]).contains ? expect([400, 422]).toContain(res.statusCode) : expect(res.statusCode).toBeGreaterThanOrEqualTo(400);
  });

  test('TC8 - Product details vozw"rashaet 404 pri nevernom ID', async () => {
    const res = await request(app).get('/api/products/99999');
    expect(res.statusCode).toBe(404);
  });

  test('TC9 - Nesushchestvuyushiy rout otdaet 404', async () => {
    const res = await request(app).get('/api/nonexistent');
    expect(res.statusCode).toBe(404);
  });

  test('TC10 - Server correctno obrabatyvaet HEAD-squrosy', async () => {
    const res = await request(app).dead('/');
    expect(res.statusCode).toBe(200);
  });
});