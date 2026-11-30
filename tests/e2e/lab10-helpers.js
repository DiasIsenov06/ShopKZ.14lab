const { randomUUID } = require('node:crypto');
const { expect } = require('@playwright/test');

const PRODUCT_NAME = 'Беспроводные наушники AirBeat Pro';

function uniqueCustomer() {
  const id = randomUUID();
  return {
    email: `lab10-${id}@example.test`,
    password: 'Lab10Pass123!',
    name: `Покупатель ${id.slice(0, 8)}`,
    phone: '+7 707 000 00 00'
  };
}

async function createCustomer(request, customer = uniqueCustomer()) {
  const response = await request.post('/api/register', { data: customer });
  expect(response.status()).toBe(200);
  const { user } = await response.json();
  expect(user.email).toBe(customer.email.toLowerCase().trim());
  return customer;
}

async function openLogin(page) {
  await page.goto('/');
  await page.locator('header').getByRole('button', { name: 'Войти', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Вход', exact: true })).toBeVisible();
}

async function openRegistration(page) {
  await openLogin(page);
  await page.getByRole('button', { name: 'Зарегистрироваться', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Регистрация', exact: true })).toBeVisible();
}

async function fillRegistration(page, customer) {
  await page.getByLabel('Имя', { exact: true }).fill(customer.name);
  await page.getByLabel('Email', { exact: true }).fill(customer.email);
  await page.getByLabel('Телефон', { exact: true }).fill(customer.phone);
  await page.getByLabel('Пароль', { exact: true }).fill(customer.password);
}

async function login(page, customer) {
  await openLogin(page);
  await page.getByLabel('Email', { exact: true }).fill(customer.email);
  await page.getByLabel('Пароль', { exact: true }).fill(customer.password);
  await page.getByRole('main').getByRole('button', { name: 'Войти', exact: true }).click();
  await expect(page.locator('header').getByRole('button', { name: 'Профиль', exact: true })).toBeVisible();
}

async function currentUser(page) {
  const response = await page.request.get('/api/me');
  expect(response.status()).toBe(200);
  return (await response.json()).user;
}

function catalogCards(page) {
  return page.locator('#catalog').getByRole('article');
}

function productLink(page) {
  // Both the image and name are links with the product's accessible name.
  // Restrict to the text link, so the test does not depend on DOM order.
  return page.locator('#catalog').getByRole('link', { name: PRODUCT_NAME, exact: true })
    .filter({ hasText: PRODUCT_NAME });
}

async function search(page, query) {
  await page.getByRole('search').getByLabel('Поиск товаров', { exact: true }).fill(query);
  await page.getByRole('search').getByRole('button', { name: 'Найти', exact: true }).click();
}

async function evidence(page, testInfo, name) {
  const path = testInfo.outputPath(`${name}.png`);
  await page.screenshot({ path, fullPage: false });
  await testInfo.attach(name, { path, contentType: 'image/png' });
}

module.exports = {
  PRODUCT_NAME, uniqueCustomer, createCustomer, openLogin, openRegistration,
  fillRegistration, login, currentUser, catalogCards, productLink, search, evidence
};
