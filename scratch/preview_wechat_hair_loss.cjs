const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2
  });

  const articleDir = path.resolve('articles/20261117-150635');
  const htmlContent = fs.readFileSync(path.join(articleDir, 'article.html'), 'utf8');

  // Replace relative image paths with file:// absolute paths for local preview
  const absoluteHtml = htmlContent.replace(/src="([^"]+)"/g, (match, p1) => {
    return `src="file://${path.join(articleDir, p1)}"`;
  });

  const previewDir = '/Users/parkerpan/.gemini/antigravity/brain/778ed6ed-dd7d-4bad-b84c-fd30676ba415/wechat_preview_hair_loss';
  fs.mkdirSync(previewDir, { recursive: true });

  const tempHtmlPath = path.join(previewDir, 'preview.html');
  fs.writeFileSync(tempHtmlPath, `<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=390, initial-scale=1.0"></head><body style="margin:0;padding:12px;background:#f5f5f5;">${absoluteHtml}</body></html>`);

  await page.goto(`file://${tempHtmlPath}`, { waitUntil: 'networkidle' });

  // First screen
  await page.screenshot({ path: path.join(previewDir, 'wechat_390_first_screen.png') });

  // Full page
  await page.screenshot({ path: path.join(previewDir, 'wechat_390_full.png'), fullPage: true });

  await browser.close();
  console.log('Mobile screenshots captured successfully!');
})();
