const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 1200, height: 1800 },
    deviceScaleFactor: 1
  });

  const articleDir = path.resolve('articles/20261118-175700');
  const htmlFile = path.resolve('scratch/xhs_cards_175700.html');
  let html = fs.readFileSync(htmlFile, 'utf8');

  const imgs = [
    'cover.png',
    '配图1.png',
    '配图2.png',
    '配图3.png',
    'toutiao-cover-1.png',
    'toutiao-cover-2.png',
    'toutiao-cover-3.png'
  ];
  for (const img of imgs) {
    const escaped = img.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    html = html.replace(
      new RegExp(`src="${escaped}"`, 'g'),
      `src="file://${path.join(articleDir, img)}"`
    );
  }

  const tempHtml = path.resolve('scratch/temp_xhs_cards_175700.html');
  fs.writeFileSync(tempHtml, html);

  await page.goto(`file://${tempHtml}`, { waitUntil: 'networkidle' });

  const cardIds = ['card1', 'card2', 'card3', 'card4'];
  const report = [];
  for (let i = 0; i < cardIds.length; i++) {
    const cardId = cardIds[i];
    const numStr = String(i + 1).padStart(2, '0');
    const outFile = path.join(articleDir, `小红书卡片-${numStr}.png`);
    const element = await page.$(`#${cardId}`);
    if (element) {
      const metrics = await page.evaluate((id) => {
        const el = document.getElementById(id);
        const rect = el.getBoundingClientRect();
        const overflow = el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1;
        let minFont = 999;
        el.querySelectorAll('*').forEach((node) => {
          const text = Array.from(node.childNodes)
            .filter((n) => n.nodeType === 3)
            .map((n) => n.textContent.trim())
            .join('');
          if (text) {
            const fsPx = parseFloat(getComputedStyle(node).fontSize);
            if (fsPx < minFont) minFont = fsPx;
          }
        });
        const footer = el.querySelector('.footer');
        let footerGap = 40;
        if (footer && footer.previousElementSibling) {
          const fRect = footer.getBoundingClientRect();
          const pRect = footer.previousElementSibling.getBoundingClientRect();
          footerGap = Math.round(fRect.top - pRect.bottom);
        }
        return {
          width: Math.round(rect.width),
          height: Math.round(rect.height),
          overflow,
          min_font_px: Math.round(minFont),
          footer_gap_px: footerGap
        };
      }, cardId);
      await element.screenshot({ path: outFile });
      report.push({ file: `小红书卡片-${numStr}.png`, ...metrics });
      console.log(`Saved ${outFile}`, JSON.stringify(metrics));
    } else {
      console.error(`Card #${cardId} not found`);
    }
  }

  await browser.close();
  console.log('SUMMARY:', JSON.stringify(report, null, 2));
})();
