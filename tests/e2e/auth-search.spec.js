const { test, expect } = require('@playwright/test');
const {
  PRODUCT_NAME, uniqueCustomer, createCustomer, openLogin, openRegistration,
  fillRegistration, login, currentUser, catalogCards, productLink, search, evidence
} = require('./lab10-helpers');

test('L10-A01: valid login opens the customer session', async ({ page, request }, testInfo) => {
  const customer = await createCustomer(request);
  await login(page, customer);
  expect((await currentUser(page)).email).toBe(customer.email);
  await expect(page.getByText(customer.name, { exact: true })).toBeVisible();
  await evidence(page, testInfo, 'login-success');
});

test('L10-A02: wrong password shows an error without authentication', async ({ page, request }, testInfo) => {
  const customer = await createCustomer(request);
  await openLogin(page);
  await page.getByLabel('Email', { exact: true }).fill(customer.email);
  await page.getByLabel('Пароль', { exact: true }).fill('WrongPassword123!');
  await page.getByRole('main').getByRole('button', { name: 'Войти', exact: true }).click();
  await expect(page.getByText('Неверный email или пароль.', { exact: true })).toBeVisible();
  expect(await currentUser(page)).toBeNull();
  await expect(page.locator('header').getByRole('button', { name: 'Войти', exact: true })).toBeVisible();
  await evidence(page, testInfo, 'login-invalid');
});

test('L10-A03: registration creates a unique customer and survives reload', async ({ page }, testInfo) => {
  const customer = uniqueCustomer();
  await openRegistration(page);
  await fillRegistration(page, customer);
  await page.getByRole('button', { name: 'Создать аккаунт', exact: true }).click();
  await expect(page.locator('header').getByRole('button', { name: 'Профиль', exact: true })).toBeVisible();
  expect((await currentUser(page)).email).toBe(customer.email);
  await page.reload();
  await expect(page.getByText(customer.name, { exact: true })).toBeVisible();
  expect((await currentUser(page)).email).toBe(customer.email);
  await evidence(page, testInfo, 'registration-success');
});

test('L10-A04: duplicate registration is rejected', async ({ page, request }, testInfo) => {
  const customer = await createCustomer(request);
  await openRegistration(page);
  await fillRegistration(page, customer);
  await page.getByRole('button', { name: 'Создать аккаунт', exact: true }).click();
  await expect(page.getByText('Пользователь с таким email уже зарегистрирован.', { exact: true })).toBeVisible();
  expect(await currentUser(page)).toBeNull();
  await evidence(page, testInfo, 'registration-duplicate');
});

test('L10-A05: login required fields block an empty submission', async ({ page }, testInfo) => {
  await openLogin(page);
  const submit = page.getByRole('main').getByRole('button', { name: 'Войти', exact: true });
  await submit.click();
  expect(await page.getByLabel('Email', { exact: true }).evaluate(input => input.validity.valueMissing)).toBe(true);
  await page.getByLabel('Email', { exact: true }).fill('missing-password@example.test');
  await submit.click();
  expect(await page.getByLabel('Пароль', { exact: true }).evaluate(input => input.validity.valueMissing)).toBe(true);
  await expect(page.getByRole('heading', { name: 'Вход', exact: true })).toBeVisible();
  expect(await currentUser(page)).toBeNull();
  await evidence(page, testInfo, 'validation-login-required');
});

test('L10-A06: registration requires name, email and password', async ({ page }, testInfo) => {
  await openRegistration(page);
  const customer = uniqueCustomer();
  for (const label of ['Имя', 'Email', 'Пароль']) {
    await test.step(`${label} is required`, async () => {
      await fillRegistration(page, customer);
      const input = page.getByLabel(label, { exact: true });
      await input.fill('');
      await page.getByRole('button', { name: 'Создать аккаунт', exact: true }).click();
      expect(await input.evaluate(field => field.validity.valueMissing)).toBe(true);
      await expect(page.getByRole('heading', { name: 'Регистрация', exact: true })).toBeVisible();
    });
  }
  expect(await currentUser(page)).toBeNull();
  await evidence(page, testInfo, 'validation-registration-required');
});

test('L10-A07: malformed registration email is rejected by the browser', async ({ page }, testInfo) => {
  await openRegistration(page);
  await fillRegistration(page, { ...uniqueCustomer(), email: 'email-without-at-sign' });
  await page.getByRole('button', { name: 'Создать аккаунт', exact: true }).click();
  expect(await page.getByLabel('Email', { exact: true }).evaluate(input => input.validity.typeMismatch)).toBe(true);
  await expect(page.getByRole('heading', { name: 'Регистрация', exact: true })).toBeVisible();
  expect(await currentUser(page)).toBeNull();
  await evidence(page, testInfo, 'validation-email-format');
});

test('L10-A08: whitespace-only name is rejected by the server', async ({ page }, testInfo) => {
  await openRegistration(page);
  await fillRegistration(page, { ...uniqueCustomer(), name: '   ' });
  await page.getByRole('button', { name: 'Создать аккаунт', exact: true }).click();
  await expect(page.getByText('Введите имя.', { exact: true })).toBeVisible();
  expect(await currentUser(page)).toBeNull();
  await evidence(page, testInfo, 'validation-whitespace-name');
});

test('L10-A09: password below six characters is rejected', async ({ page }, testInfo) => {
  await openRegistration(page);
  await fillRegistration(page, { ...uniqueCustomer(), password: '12345' });
  await page.getByRole('button', { name: 'Создать аккаунт', exact: true }).click();
  await expect(page.getByText('Пароль должен содержать не менее 6 символов.', { exact: true })).toBeVisible();
  expect(await currentUser(page)).toBeNull();
  await evidence(page, testInfo, 'validation-short-password');
});

test('L10-A10: registration normalizes surrounding spaces and email case', async ({ page }, testInfo) => {
  const customer = uniqueCustomer();
  await openRegistration(page);
  await fillRegistration(page, {
    ...customer, name: `   ${customer.name}   `, email: `  ${customer.email.toUpperCase()}  `
  });
  await page.getByRole('button', { name: 'Создать аккаунт', exact: true }).click();
  await expect(page.locator('header').getByRole('button', { name: 'Профиль', exact: true })).toBeVisible();
  const user = await currentUser(page);
  expect(user.email).toBe(customer.email);
  expect(user.name).toBe(customer.name);
  await evidence(page, testInfo, 'registration-normalized');
});

test('L10-A11: logout removes the session after reload', async ({ page, request }, testInfo) => {
  const customer = await createCustomer(request);
  await login(page, customer);
  await page.locator('header').getByRole('button', { name: 'Выйти', exact: true }).click();
  await expect(page.locator('header').getByRole('button', { name: 'Войти', exact: true })).toBeVisible();
  expect(await currentUser(page)).toBeNull();
  await page.reload();
  await expect(page.locator('header').getByRole('button', { name: 'Войти', exact: true })).toBeVisible();
  await expect(page.locator('header').getByRole('button', { name: 'Профиль', exact: true })).toHaveCount(0);
  expect(await currentUser(page)).toBeNull();
  const cart = await page.request.get('/api/cart');
  expect(cart.status()).toBe(401);
  await evidence(page, testInfo, 'login-logout');
});

test('L10-S01: existing search ignores case and surrounding spaces', async ({ page }, testInfo) => {
  await page.goto('/');
  await search(page, '   НАУШНИКИ   ');
  await expect(catalogCards(page)).toHaveCount(1);
  await expect(catalogCards(page)).toContainText(PRODUCT_NAME);
  await expect(page.getByLabel('Поиск товаров', { exact: true })).toHaveValue('НАУШНИКИ');
  await evidence(page, testInfo, 'search-existing');
});

test('L10-S02: missing search shows a useful empty state', async ({ page }, testInfo) => {
  await page.goto('/');
  await search(page, 'Несуществующий товар Lab10 ZZZ');
  await expect(catalogCards(page)).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Ничего не нашли', exact: true })).toBeVisible();
  await expect(page.locator('#catalog').getByText('Попробуйте другой запрос или измените фильтры.', { exact: true })).toBeVisible();
  await evidence(page, testInfo, 'search-missing');
});

test('L10-S03: clearing search restores the catalog', async ({ page }, testInfo) => {
  await page.goto('/');
  await expect(catalogCards(page)).toHaveCount(12);
  await search(page, 'Несуществующий товар Lab10 ZZZ');
  await expect(catalogCards(page)).toHaveCount(0);
  await search(page, '');
  await expect(catalogCards(page)).toHaveCount(12);
  await expect(page.getByLabel('Поиск товаров', { exact: true })).toHaveValue('');
  await expect(page.getByRole('heading', { name: 'Ничего не нашли', exact: true })).toHaveCount(0);
  await evidence(page, testInfo, 'search-cleared');
});

test('L10-S04: markup in search is rendered as text', async ({ page }, testInfo) => {
  const query = '<img src=x onerror="window.lab10Injected=true">';
  await page.goto('/');
  await search(page, query);
  await expect(page.getByRole('button', { name: `Поиск: ${query} ×`, exact: true })).toBeVisible();
  await expect(page.getByLabel('Поиск товаров', { exact: true })).toHaveValue(query);
  await expect(catalogCards(page)).toHaveCount(0);
  expect(await page.evaluate(() => window.lab10Injected === undefined)).toBe(true);
  await evidence(page, testInfo, 'validation-search-escaping');
});

test('L10-N01: main, catalog, product, cart and return links work', async ({ page }, testInfo) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Хорошие вещи. Ваш ритм жизни.' })).toBeVisible();
  await page.locator('header').getByRole('button', { name: 'Каталог', exact: true }).click();
  await expect(catalogCards(page)).toHaveCount(12);
  await productLink(page).click();
  await expect(page.getByRole('heading', { name: PRODUCT_NAME, exact: true })).toBeVisible();
  await page.getByRole('main').getByRole('link', { name: 'Каталог', exact: true }).click();
  await expect(catalogCards(page)).toHaveCount(12);
  await productLink(page).click();
  await page.locator('header').getByRole('button', { name: 'Корзина', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Корзина', exact: true })).toBeVisible();
  await expect(page.getByText('Корзина пуста.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Перейти в каталог', exact: true }).click();
  await expect(catalogCards(page)).toHaveCount(12);
  await page.locator('header').getByRole('link', { name: /^Shop\s*KZ$/i }).click();
  await expect(page.getByRole('heading', { name: 'Хорошие вещи. Ваш ритм жизни.' })).toBeVisible();
  await evidence(page, testInfo, 'navigation-main');
});

test('L10-N02: browser Back and Forward restore product and cart', async ({ page }, testInfo) => {
  await page.goto('/');
  await page.locator('header').getByRole('button', { name: 'Каталог', exact: true }).click();
  await productLink(page).click();
  await expect(page.getByRole('heading', { name: PRODUCT_NAME, exact: true })).toBeVisible();
  await page.locator('header').getByRole('button', { name: 'Корзина', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Корзина', exact: true })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/#product\?id=p001$/);
  await expect(page.getByRole('heading', { name: PRODUCT_NAME, exact: true })).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/#cart$/);
  await expect(page.getByRole('heading', { name: 'Корзина', exact: true })).toBeVisible();
  await evidence(page, testInfo, 'navigation-history');
});
