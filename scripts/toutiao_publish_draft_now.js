#!/usr/bin/env node
/**
 * Publish a specific existing Toutiao Weitoutiao draft from https://mp.toutiao.com/profile_v4/manage/draft
 * Usage:
 *   NODE_PATH=... node scripts/toutiao_publish_draft_now.js --prefix "刚喝完水或走到洗手池"
 */

const { chromium } = require('playwright');
const path = require('path');
const os = require('os');

const USER_DATA_DIR = process.env.TOUTIAO_CHROME_PROFILE || path.join(os.homedir(), '.toutiao_chrome_profile');

function norm(s) {
  return String(s || '')
    .replace(/[\s\u3000\u200b\r\n]+/g, '')
    .replace(/[，。！？：；、“”‘’（）()【】\[\]—\-·,.!?:;"']/g, '')
    .toLowerCase();
}

async function main() {
  const args = process.argv.slice(2);
  const pIdx = args.indexOf('--prefix');
  const dryRun = args.includes('--dry-run');
  const prefix = pIdx !== -1 ? args[pIdx + 1] : '';
  if (!prefix || prefix.length < 6) {
    console.error('Usage: node scripts/toutiao_publish_draft_now.js --prefix "<首句前10-20字>" [--dry-run]');
    process.exit(1);
  }
  const normPrefix = norm(prefix);

  const ctx = await chromium.launchPersistentContext(USER_DATA_DIR, {
    channel: 'chrome',
    headless: false,
    viewport: { width: 1440, height: 920 },
    locale: 'zh-CN',
    args: ['--disable-blink-features=AutomationControlled', '--no-sandbox', '--disable-infobars'],
  });

  try {
    const page = ctx.pages()[0] || await ctx.newPage();
    await page.goto('https://mp.toutiao.com/profile_v4/manage/draft', { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(3500);
    if (page.url().includes('/login')) {
      throw new Error('今日头条登录态失效，请先重新登录');
    }

    // Scroll to find the target weitoutiao draft card
    let found = false;
    for (let r = 0; r < 18; r++) {
      found = await page.evaluate((np) => {
        const clean = (s) => String(s || '').replace(/[\s\u3000\u200b\r\n]+/g, '').replace(/[，。！？：；、“”‘’（）()【】\[\]—\-·,.!?:;"']/g, '').toLowerCase();
        const editBtns = Array.from(document.querySelectorAll('button, a, span')).filter(el => (el.innerText || '').trim() === '编辑' && el.children.length === 0);
        for (const editEl of editBtns) {
          let cur = editEl.parentElement;
          for (let up = 0; up < 9 && cur; up++) {
            const t = (cur.innerText || '').trim();
            if (t.includes('编辑') && t.includes('删除') && !t.includes('体裁：') && t.length < 1400) {
              if (clean(t).includes(np)) {
                editEl.setAttribute('data-agy-wtt-edit', '1');
                cur.scrollIntoView({ block: 'center' });
                return true;
              }
            }
            cur = cur.parentElement;
          }
        }
        window.scrollBy(0, 900);
        return false;
      }, normPrefix);
      if (found) break;
      await page.waitForTimeout(700);
    }

    if (!found) {
      throw new Error(`在今日头条草稿箱中未找到匹配微头条草稿: ${prefix}`);
    }

    const [newPage] = await Promise.all([
      ctx.waitForEvent('page', { timeout: 6000 }).catch(() => null),
      page.locator('[data-agy-wtt-edit="1"]').first().click(),
    ]);
    const editPage = newPage || page;
    await editPage.waitForLoadState('domcontentloaded');
    await editPage.waitForTimeout(4500);

    const check = await editPage.evaluate(() => {
      const editor = document.querySelector('.ProseMirror, [contenteditable="true"]');
      const txt = editor ? (editor.innerText || '').trim() : '';
      const imgs = document.querySelectorAll('.image-item img, [class*="image"] img, [class*="upload"] img').length;
      return { url: location.href, len: txt.length, imgs, snippet: txt.slice(0, 60) };
    });
    console.log('Loaded Weitoutiao draft:', JSON.stringify(check));
    if (check.len < 80) {
      throw new Error(`微头条草稿正文异常过短 (${check.len} 字)，中止发布`);
    }

    if (dryRun) {
      console.log('DRY-RUN PASS: draft located and verified.');
      return;
    }

    const pubBtn = editPage.locator('button.byte-btn-primary:has-text("发布")').last();
    await pubBtn.click();
    await editPage.waitForTimeout(3000);

    // Handle possible secondary confirm dialog
    const confirmBtn = editPage.locator('.byte-modal button.byte-btn-primary:has-text("确认"), .byte-modal button.byte-btn-primary:has-text("确定"), .byte-modal button.byte-btn-primary:has-text("发布")').last();
    if (await confirmBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
      await confirmBtn.click();
      await editPage.waitForTimeout(3000);
    }

    const afterUrl = editPage.url();
    const afterText = await editPage.evaluate(() => (document.body.innerText || '').slice(0, 400));
    console.log('PUBLISH RESULT:', { afterUrl, hasSuccess: afterText.includes('发布成功') || !afterUrl.includes('/weitoutiao/publish') });
  } finally {
    await ctx.close();
  }
}

main().catch((err) => {
  console.error('ERROR:', err.message);
  process.exit(1);
});
