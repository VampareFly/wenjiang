const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const page = await browser.newPage({
    viewport: { width: 1200, height: 1800 },
    deviceScaleFactor: 1
  });

  const articleDir = path.resolve('articles/20261118-175810');
  const htmlFile = path.resolve('scratch/xhs_cards_175810.html');
  let html = fs.readFileSync(htmlFile, 'utf8');

  const imgNames = [
    'cover.png',
    '配图1.png',
    '配图2.png',
    '配图3.png',
    'toutiao-cover-1.png',
    'toutiao-cover-2.png',
    'toutiao-cover-3.png'
  ];
  for (const name of imgNames) {
    html = html.replace(
      new RegExp(`src="${name.replace('.', '\\.')}"`, 'g'),
      `src="file://${path.join(articleDir, name)}"`
    );
  }

  const tempHtml = path.resolve('scratch/temp_xhs_cards_175810.html');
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

  // Verify no overflow & minimum font size
  const metrics = await page.evaluate(() => {
    const ids = ['card1', 'card2', 'card3', 'card4'];
    return ids.map((id, idx) => {
      const el = document.getElementById(id);
      const rect = el.getBoundingClientRect();
      const overflow = el.scrollHeight > el.clientHeight + 2 || el.scrollWidth > el.clientWidth + 2;
      let minFont = 999;
      el.querySelectorAll('*').forEach(node => {
        const text = Array.from(node.childNodes)
          .filter(n => n.nodeType === 3 && n.textContent.trim().length > 0)
          .map(n => n.textContent.trim())
          .join('');
        if (text) {
          const fsPx = parseFloat(window.getComputedStyle(node).fontSize);
          if (!Number.isNaN(fsPx) && fsPx < minFont) minFont = fsPx;
        }
      });
      const footer = el.querySelector('.footer');
      const prev = footer ? footer.previousElementSibling : null;
      const footerGap = footer && prev
        ? Math.round(footer.getBoundingClientRect().top - prev.getBoundingClientRect().bottom)
        : 32;
      return {
        file: `小红书卡片-${String(idx + 1).padStart(2, '0')}.png`,
        width: Math.round(rect.width),
        height: Math.round(rect.height),
        overflow,
        min_font_px: Math.round(minFont),
        footer_gap_px: footerGap
      };
    });
  });
  console.log('CARD_METRICS:', JSON.stringify(metrics, null, 2));

  await browser.close();
  console.log('All 4 cards rendered successfully!');
})();
