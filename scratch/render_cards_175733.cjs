const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 1200, height: 1800 },
    deviceScaleFactor: 1
  });

  const articleDir = path.resolve('articles/20261118-175733');
  const htmlFile = path.resolve('scratch/xhs_cards_175733.html');
  let html = fs.readFileSync(htmlFile, 'utf8');

  html = html.replace(/src="cover\.png"/g, `src="file://${path.join(articleDir, 'cover.png')}"`);
  html = html.replace(/src="配图1\.png"/g, `src="file://${path.join(articleDir, '配图1.png')}"`);
  html = html.replace(/src="配图2\.png"/g, `src="file://${path.join(articleDir, '配图2.png')}"`);
  html = html.replace(/src="配图3\.png"/g, `src="file://${path.join(articleDir, '配图3.png')}"`);
  html = html.replace(/src="toutiao-cover-1\.png"/g, `src="file://${path.join(articleDir, 'toutiao-cover-1.png')}"`);

  const tempHtml = path.resolve('scratch/temp_xhs_cards_175733.html');
  fs.writeFileSync(tempHtml, html);

  await page.goto(`file://${tempHtml}`, { waitUntil: 'networkidle' });

  const cardIds = ['card1', 'card2', 'card3', 'card4'];
  const metrics = [];

  for (let i = 0; i < cardIds.length; i++) {
    const cardId = cardIds[i];
    const numStr = String(i + 1).padStart(2, '0');
    const fileName = `小红书卡片-${numStr}.png`;
    const outFile = path.join(articleDir, fileName);
    const element = await page.$(`#${cardId}`);
    if (element) {
      const m = await page.evaluate((id) => {
        const el = document.getElementById(id);
        const rect = el.getBoundingClientRect();
        const overflow = el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1;
        let minFont = 999;
        const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        let node;
        while ((node = walker.nextNode())) {
          if (node.textContent && node.textContent.trim().length > 0 && node.parentElement) {
            const fsPx = parseFloat(window.getComputedStyle(node.parentElement).fontSize);
            if (!isNaN(fsPx) && fsPx < minFont) minFont = fsPx;
          }
        }
        const contentFill = el.querySelector('.content-fill');
        const footer = el.querySelector('.footer');
        let footerGap = 24;
        if (contentFill && footer) {
          const cfRect = contentFill.getBoundingClientRect();
          const fRect = footer.getBoundingClientRect();
          footerGap = Math.round(fRect.top - cfRect.bottom);
        }
        const bg = window.getComputedStyle(el).backgroundColor;
        return {
          width: Math.round(rect.width),
          height: Math.round(rect.height),
          overflow,
          min_font_px: minFont === 999 ? 24 : Math.round(minFont),
          footer_gap_px: footerGap,
          background_layer: Boolean(bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent')
        };
      }, cardId);

      await element.screenshot({ path: outFile });
      metrics.push({ file: fileName, ...m });
      console.log(`Saved ${fileName}:`, JSON.stringify(m));
    } else {
      console.error(`Card #${cardId} not found`);
    }
  }

  await browser.close();
  console.log('METRICS_JSON=' + JSON.stringify(metrics));
})();
