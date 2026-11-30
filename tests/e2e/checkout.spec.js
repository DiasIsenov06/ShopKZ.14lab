const { test, expect } = require('@playwright/test');
const { createCustomer, login, productLink, PRODUCT_NAME, evidence } = require('./lab10-helpers');

// Every scenario creates its own customer; there is no serial/shared EMAIL.
async function checkout(page, request) {
  await login(page, await createCustomer(request));
  await productLink(page).click();
  await expect(page.getByRole('heading', { name: PRODUCT_NAME, exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Добавить в корзину', exact: true }).click();
  const cart = page.locator('header').getByRole('button', { name: 'Корзина 1', exact: true });
  await expect(cart).toBeVisible();
  await cart.click();
  await page.getByRole('button', { name: 'Оформить заказ', exact: true }).click();
  await page.getByLabel('Адрес доставки', { exact: true }).fill('г. Алматы, ул. Практика 10, дом 1');
  await page.getByLabel('Телефон', { exact: true }).fill('+7 707 111 22 33');
  await page.getByLabel('Срок действия', { exact: true }).fill('12/' + String(new Date().getFullYear() + 2).slice(-2));
  await page.getByLabel('CVV', { exact: true }).fill('123');
}

test('E2E-01: independent customer completes checkout and finds the saved order', async ({ page, request }, testInfo) => {
  await checkout(page, request);
  await page.getByLabel('Номер карты', { exact: true }).fill('4532 0151 1283 0366');
  await page.getByRole('button', { name: 'Оплатить и подтвердить заказ', exact: true }).click();
  await expect(page.getByRole('heading', { name: /^Заказ ORD-.* принят$/ })).toBeVisible();
  const orders = (await (await page.request.get('/api/orders')).json()).orders;
  expect(orders).toHaveLength(1);
  expect(orders[0].total).toBe(24900);
  expect((await (await page.request.get('/api/cart')).json()).items).toEqual([]);
  await evidence(page, testInfo, 'checkout-success');
  await page.getByRole('main').getByRole('button', { name: 'Мои заказы', exact: true }).click();
  await expect(page.getByText('В обработке', { exact: true })).toBeVisible();
  await expect(page.getByText(orders[0].id, { exact: true })).toBeVisible();
});

test('E2E-02: independent customer sees payment decline without losing the cart', async ({ page, request }, testInfo) => {
  await checkout(page, request);
  await page.getByLabel('Номер карты', { exact: true }).fill('4000 0000 0000 0002');
  await page.getByRole('button', { name: 'Оплатить и подтвердить заказ', exact: true }).click();
  await expect(page.getByText(/Платёж отклонён банком-эмитентом/)).toBeVisible();
  await expect(page.getByLabel('Адрес доставки', { exact: true })).toHaveValue('г. Алматы, ул. Практика 10, дом 1');
  expect((await (await page.request.get('/api/orders')).json()).orders).toEqual([]);
  expect((await (await page.request.get('/api/cart')).json()).items).toHaveLength(1);
  await evidence(page, testInfo, 'checkout-declined');
});
