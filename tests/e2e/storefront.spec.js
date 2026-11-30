const { test, expect } = require('@playwright/test');
const { catalogCards, productLink, search, evidence, fillRegistration, uniqueCustomer } = require('./lab10-helpers');

async function noOverflow(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
}
async function reachable(locator, page) {
  await expect(locator).toBeVisible();
  await expect(locator).toBeEnabled();
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize().width + 1);
}
for (const width of [360, 390, 768, 1024, 1440]) {
  test('L10-R' + width + ': responsive search, auth forms, cart and filters at ' + width + 'px', async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    await expect(catalogCards(page)).toHaveCount(12);
    await noOverflow(page);
    await reachable(page.getByLabel('Поиск товаров', { exact: true }), page);
    await reachable(page.locator('header').getByRole('button', { name: 'Войти', exact: true }), page);
    await reachable(page.locator('header').getByRole('button', { name: 'Корзина', exact: true }), page);
    await evidence(page, testInfo, (width < 800 ? 'mobile-' : 'desktop-') + width);
    await search(page, 'наушники');
    await expect(catalogCards(page)).toHaveCount(1);
    await search(page, '');
    await expect(catalogCards(page)).toHaveCount(12);
    if (width <= 800) {
      await reachable(page.getByRole('button', { name: 'Фильтры', exact: true }), page);
      await page.getByRole('button', { name: 'Фильтры', exact: true }).click();
      const dialog = page.getByRole('dialog', { name: 'Фильтры', exact: true });
      await dialog.getByRole('spinbutton', { name: 'Цена до', exact: true }).fill('20000');
      await dialog.getByRole('checkbox', { name: 'Только в наличии', exact: true }).check();
      await dialog.getByRole('button', { name: 'Применить', exact: true }).click();
      await expect(catalogCards(page)).toHaveCount(4);
      await page.getByRole('button', { name: 'Фильтры (2)', exact: true }).click();
      await page.keyboard.press('Escape');
      await expect(dialog).toHaveCount(0);
      await page.getByRole('button', { name: 'Сбросить всё', exact: true }).click();
    } else {
      const filters = page.getByRole('complementary', { name: 'Фильтры каталога', exact: true });
      await reachable(filters.getByRole('button', { name: 'Применить', exact: true }), page);
      await filters.getByRole('spinbutton', { name: 'Цена до', exact: true }).fill('20000');
      await filters.getByRole('checkbox', { name: 'Только в наличии', exact: true }).check();
      await filters.getByRole('button', { name: 'Применить', exact: true }).click();
      await expect(catalogCards(page)).toHaveCount(4);
      await page.getByRole('button', { name: 'Сбросить всё', exact: true }).click();
    }
    await noOverflow(page);
    await productLink(page).click();
    await reachable(page.getByRole('button', { name: 'Добавить в корзину', exact: true }), page);
    await page.getByRole('button', { name: 'Добавить в корзину', exact: true }).click();
    await page.locator('header').getByRole('button', { name: 'Корзина 1', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Корзина', exact: true })).toBeVisible();
    await reachable(page.getByRole('button', { name: 'Оформить заказ', exact: true }), page);
    await noOverflow(page);
    await page.locator('header').getByRole('button', { name: 'Войти', exact: true }).click();
    await reachable(page.getByLabel('Email', { exact: true }), page);
    await page.getByLabel('Email', { exact: true }).fill('wrong@example.test');
    await page.getByLabel('Пароль', { exact: true }).fill('WrongPassword');
    await reachable(page.getByRole('main').getByRole('button', { name: 'Войти', exact: true }), page);
    await noOverflow(page);
    await page.getByRole('button', { name: 'Зарегистрироваться', exact: true }).click();
    await fillRegistration(page, uniqueCustomer());
    for (const label of ['Имя', 'Email', 'Телефон', 'Пароль']) await reachable(page.getByLabel(label, { exact: true }), page);
    await reachable(page.getByRole('button', { name: 'Создать аккаунт', exact: true }), page);
    await noOverflow(page);
    await evidence(page, testInfo, 'responsive-registration-' + width);
  });
}
test('guest theme, wishlist, compare and cart survive reload', async ({ page }) => {
  await page.goto('/');
  await expect(catalogCards(page)).toHaveCount(12);
  await page.getByRole('combobox', { name: 'Цветовая тема', exact: true }).selectOption('dark');
  const product = catalogCards(page).filter({ has: page.getByText('Беспроводные наушники AirBeat Pro', { exact: true }) });
  await product.getByRole('button', { name: 'В избранное', exact: true }).click();
  await product.getByRole('button', { name: 'Сравнить товар', exact: true }).click();
  await product.getByRole('button', { name: 'В корзину', exact: true }).click();
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  for (const name of ['Корзина 1', 'Избранное 1', 'Сравнение 1']) await expect(page.locator('header').getByRole('button', { name, exact: true })).toBeVisible();
});
test('L10-F01: reversed price range is rejected and catalog remains intact', async ({ page }, testInfo) => {
  await page.goto('/');
  await expect(catalogCards(page)).toHaveCount(12);
  const filters = page.getByRole('complementary', { name: 'Фильтры каталога', exact: true });
  await filters.getByRole('spinbutton', { name: 'Цена от', exact: true }).fill('30000');
  await filters.getByRole('spinbutton', { name: 'Цена до', exact: true }).fill('10000');
  await filters.getByRole('button', { name: 'Применить', exact: true }).click();
  await expect(page.getByText('Цена «от» не должна превышать цену «до».', { exact: true })).toBeVisible();
  await expect(catalogCards(page)).toHaveCount(12);
  await evidence(page, testInfo, 'validation-price-range');
});
