const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

async function renderCardsForArticle(articleDirName, htmlFileName) {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 1200, height: 1800 },
    deviceScaleFactor: 1
  });

  const articleDir = path.resolve(`articles/${articleDirName}`);
  const htmlFile = path.resolve(`scratch/${htmlFileName}`);
  let html = fs.readFileSync(htmlFile, 'utf8');

  // Replace relative image references with absolute file paths
  html = html.replace(/src="cover\.png"/g, `src="file://${path.join(articleDir, 'cover.png')}"`);
  html = html.replace(/src="配图1\.png"/g, `src="file://${path.join(articleDir, '配图1.png')}"`);
  html = html.replace(/src="配图2\.png"/g, `src="file://${path.join(articleDir, '配图2.png')}"`);
  html = html.replace(/src="配图3\.png"/g, `src="file://${path.join(articleDir, '配图3.png')}"`);

  const tempHtml = path.resolve(`scratch/temp_${htmlFileName}`);
  fs.writeFileSync(tempHtml, html);

  await page.goto(`file://${tempHtml}`, { waitUntil: 'networkidle' });

  const cardIds = ['card1', 'card2', 'card3', 'card4'];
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
  console.log(`Rendered cards for ${articleDirName} successfully!`);
}

(async () => {
  const target = process.argv[2];
  if (target === 'topic1' || !target) {
    await renderCardsForArticle('20261123-102658', 'xhs_cards_20261123_topic1.html');
  }
  if (target === 'topic5' || !target) {
    await renderCardsForArticle('20261123-102721', 'xhs_cards_20261123_topic5.html');
  }
})();
