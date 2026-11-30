const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('@playwright/test');

(async () => {
  const directory = path.resolve(__dirname, '..');
  const qa = path.join(directory, 'pdf-qa');
  fs.mkdirSync(qa, { recursive: true });
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 960 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(pathToFileURL(path.join(directory, 'report.html')).href);
    await page.locator('img').last().waitFor({ state: 'attached' });
    const rendered = await page.evaluate(() => ({
      title: document.title, language: document.documentElement.lang,
      images: document.images.length,
      brokenImages: Array.from(document.images).filter(image => !image.complete || image.naturalWidth === 0).map(image => image.src),
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      links: Array.from(document.querySelectorAll('a[href]')).map(a => a.getAttribute('href'))
    }));
    const missingLinks = rendered.links.filter(value => !/^(#|https?:)/.test(value)).filter(value => !fs.existsSync(path.resolve(directory, decodeURIComponent(value.split('#')[0]))));
    await page.screenshot({ path: path.join(qa, 'html-cover.png') });
    await page.locator('#results').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(qa, 'html-results.png') });
    const result = { ...rendered, links: rendered.links.length, missingLinks, pageErrors: errors, browser: 'Microsoft Edge', engine: 'Chromium', browserVersion: browser.version() };
    fs.writeFileSync(path.join(directory, 'html-verification.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify(result, null, 2));
    if (rendered.brokenImages.length || missingLinks.length || errors.length || rendered.overflow) process.exitCode = 1;
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
