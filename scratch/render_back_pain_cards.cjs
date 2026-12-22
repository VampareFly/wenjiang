const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 1200, height: 1800 },
    deviceScaleFactor: 1
  });

  const articleDir = path.resolve('articles/20261117-154823');
  const htmlFile = path.resolve('scratch/xhs_cards_back_pain.html');
  let html = fs.readFileSync(htmlFile, 'utf8');

  // Replace relative image references with absolute file paths
  html = html.replace(/src="cover\.png"/g, `src="file://${path.join(articleDir, 'cover.png')}"`);
  html = html.replace(/src="配图1\.png"/g, `src="file://${path.join(articleDir, '配图1.png')}"`);
  html = html.replace(/src="配图2\.png"/g, `src="file://${path.join(articleDir, '配图2.png')}"`);
  html = html.replace(/src="配图3\.png"/g, `src="file://${path.join(articleDir, '配图3.png')}"`);

  const tempHtml = path.resolve('scratch/temp_xhs_cards_back_pain.html');
  fs.writeFileSync(tempHtml, html);

  await page.goto(`file://${tempHtml}`, { waitUntil: 'networkidle' });

  const cardIds = ['card-01', 'card-02', 'card-03', 'card-04'];
  for (let i = 0; i < cardIds.length; i++) {
    const cardId = cardIds[i];
    const numStr = String(i + 1).padStart(2, '0');
    const outFile = path.join(articleDir, `小红书卡片-${numStr}.png`);
    const element = await page.$(`#${cardId}`);
    if (element) {
      await element.screenshot({ path: outFile });
      console.log(`Saved ${outFile}`);
    } else {
      console.error(`Card #${cardId} not found`);
    }
  }

  await browser.close();
  console.log('All 4 cards rendered successfully!');
})();
