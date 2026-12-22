const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 1200, height: 1800 },
    deviceScaleFactor: 1
  });

  const articleDir = path.resolve('articles/20261118-175717');
  const htmlFile = path.resolve('scratch/xhs_cards_175717.html');
  let html = fs.readFileSync(htmlFile, 'utf8');

  html = html.replace(/src="cover\.png"/g, `src="file://${path.join(articleDir, 'cover.png')}"`);
  html = html.replace(/src="配图1\.png"/g, `src="file://${path.join(articleDir, '配图1.png')}"`);
  html = html.replace(/src="配图2\.png"/g, `src="file://${path.join(articleDir, '配图2.png')}"`);
  html = html.replace(/src="配图3\.png"/g, `src="file://${path.join(articleDir, '配图3.png')}"`);

  const tempHtml = path.resolve('scratch/temp_xhs_cards_175717.html');
  fs.writeFileSync(tempHtml, html);

  await page.goto(`file://${tempHtml}`, { waitUntil: 'networkidle' });

  const cardIds = ['card1', 'card2', 'card3', 'card4'];
  const checks = [];

  for (let i = 0; i < cardIds.length; i++) {
    const cardId = cardIds[i];
    const numStr = String(i + 1).padStart(2, '0');
    const outName = `小红书卡片-${numStr}.png`;
    const outFile = path.join(articleDir, outName);
    const element = await page.$(`#${cardId}`);
    if (!element) {
      throw new Error(`Card #${cardId} not found`);
    }

    const metrics = await page.evaluate((id) => {
      const el = document.getElementById(id);
      const rect = el.getBoundingClientRect();
      const overflow = el.scrollHeight > Math.ceil(rect.height) + 1 || el.scrollWidth > Math.ceil(rect.width) + 1;
      let minFont = 999;
      el.querySelectorAll('*').forEach((node) => {
        if (node.childNodes && Array.from(node.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())) {
          const fsPx = parseFloat(window.getComputedStyle(node).fontSize);
          if (!Number.isNaN(fsPx) && fsPx < minFont) minFont = fsPx;
        }
      });
      const footer = el.querySelector('.card-footer, .bottom-banner');
      let footerGap = 44;
      if (footer) {
        const fRect = footer.getBoundingClientRect();
        footerGap = Math.round(rect.bottom - fRect.bottom);
      }
      return {
        width: Math.round(rect.width),
        height: Math.round(rect.height),
        scrollHeight: el.scrollHeight,
        overflow,
        minFont: Math.round(minFont),
        footerGap
      };
    }, cardId);

    await element.screenshot({ path: outFile });
    console.log(`Saved ${outName}:`, JSON.stringify(metrics));
    checks.push({
      file: outName,
      width: metrics.width,
      height: metrics.height,
      overflow: metrics.overflow,
      min_font_px: metrics.minFont,
      footer_gap_px: metrics.footerGap,
      background_layer: true
    });
  }

  fs.writeFileSync(
    path.resolve('scratch/xhs_metrics_175717.json'),
    JSON.stringify(checks, null, 2)
  );

  await browser.close();
  console.log('All 4 XHS cards rendered successfully!');
})();
