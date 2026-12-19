const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');

const USER_DATA_DIR = path.join(os.homedir(), '.xhs_chrome_profile');

async function getBrowserContext(headless = true) {
  return await chromium.launchPersistentContext(USER_DATA_DIR, {
    channel: 'chrome',
    headless,
    viewport: { width: 1440, height: 900 },
    locale: 'zh-CN',
    userAgent:
      'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36',
    args: [
      '--disable-blink-features=AutomationControlled',
      '--no-sandbox',
      '--disable-infobars',
    ],
  });
}

function isLoggedInUrl(url) {
  const s = String(url || '');
  return s.includes('creator.xiaohongshu.com') && !s.includes('/login');
}

async function checkLogin() {
  console.log('==> 正在检测小红书创作者平台登录态...');
  const ctx = await getBrowserContext(true);
  try {
    const page = ctx.pages()[0] || (await ctx.newPage());
    await page.goto('https://creator.xiaohongshu.com/new/home', {
      waitUntil: 'domcontentloaded',
      timeout: 30000,
    });
    await page.waitForTimeout(3500);
    if (isLoggedInUrl(page.url())) {
      console.log(`✓ 小红书创作者登录态有效 (${page.url()})`);
      return true;
    }
    console.log(`✗ 小红书未登录或登录态已过期 (${page.url()})`);
    return false;
  } finally {
    await Promise.race([ctx.close().catch(() => {}), new Promise((r) => setTimeout(r, 3000))]);
  }
}

async function interactiveLogin() {
  console.log('==> 正在打开小红书创作者服务平台，请扫码或手机号登录...');
  const ctx = await getBrowserContext(false);
  try {
    const page = ctx.pages()[0] || (await ctx.newPage());
    await page.goto('https://creator.xiaohongshu.com/login', {
      waitUntil: 'domcontentloaded',
      timeout: 30000,
    });
    const deadline = Date.now() + 180000;
    while (Date.now() < deadline) {
      if (isLoggedInUrl(page.url())) break;
      await page.waitForTimeout(1000);
    }
    if (!isLoggedInUrl(page.url())) {
      throw new Error('等待小红书扫码登录超时（180秒）');
    }
    await page.waitForTimeout(3000);
    console.log(`✓ 小红书创作者平台登录成功！(${page.url()})`);
    return true;
  } finally {
    await Promise.race([ctx.close().catch(() => {}), new Promise((r) => setTimeout(r, 3000))]);
  }
}

async function fetchStats(outputPath, headless = true) {
  console.log('==> 正在拉取小红书创作者后台数据（账号概览 + 笔记数据 + 作品管理）...');
  const ctx = await getBrowserContext(headless);
  const captured = {};

  try {
    const page = ctx.pages()[0] || (await ctx.newPage());

    page.on('response', async (res) => {
      try {
        const url = res.url();
        if (!url.includes('xiaohongshu.com') || res.status() !== 200) return;
        const ct = (res.headers()['content-type'] || '').toLowerCase();
        if (!ct.includes('json')) return;
        if (
          !url.includes('/api/galaxy/creator/') &&
          !url.includes('/api/sns/') &&
          !url.includes('datacenter') &&
          !url.includes('note') &&
          !url.includes('account')
        ) {
          return;
        }
        const json = await res.json();
        const key = url.split('?')[0].replace(/^https?:\/\/[^/]+/, '');
        if (!captured[key]) captured[key] = [];
        if (captured[key].length < 15) {
          captured[key].push({ url, data: json });
        }
      } catch {
        // ignore non-json or aborted responses
      }
    });

    // 1. Home dashboard (account summary + recent overview)
    await page.goto('https://creator.xiaohongshu.com/new/home', {
      waitUntil: 'domcontentloaded',
      timeout: 30000,
    });
    await page.waitForTimeout(4500);
    if (!isLoggedInUrl(page.url())) {
      console.error('❌ 小红书创作者登录态已过期，请先运行 --login 登录');
      process.exitCode = 2;
      return;
    }
    console.log('  ✓ 登录态有效，正在抓取账号概览...');

    const homeDom = await page.evaluate(() => {
      const text = (document.body && document.body.innerText) || '';
      return text.slice(0, 2000);
    });

    // 2. Account analytics page
    console.log('  - 正在访问「账号概览」数据页...');
    await page.goto('https://creator.xiaohongshu.com/statistics/account', {
      waitUntil: 'domcontentloaded',
      timeout: 30000,
    });
    await page.waitForTimeout(4000);

    // 3. Note data analysis page (impressions, reads, CTR, likes, collects, comments, fan gains)
    console.log('  - 正在访问「笔记分析」数据页...');
    await page.goto('https://creator.xiaohongshu.com/statistics/data-analysis', {
      waitUntil: 'domcontentloaded',
      timeout: 30000,
    });
    await page.waitForTimeout(5000);

    // Try clicking "全部" or pagination next buttons up to 5 pages to gather more notes
    for (let p = 0; p < 5; p++) {
      const clickedNext = await page.evaluate(() => {
        const nextBtns = Array.from(
          document.querySelectorAll('button.btn-next, .d-pagination-next, li.next, [aria-label*="next" i]')
        );
        for (const btn of nextBtns) {
          const disabled =
            btn.disabled ||
            btn.classList.contains('disabled') ||
            btn.getAttribute('aria-disabled') === 'true';
          if (!disabled && btn.offsetParent !== null) {
            btn.click();
            return true;
          }
        }
        return false;
      });
      if (!clickedNext) break;
      await page.waitForTimeout(2200);
    }

    // 4. Note manager page (full list of published notes)
    console.log('  - 正在访问「笔记管理」页抓取完整作品列表...');
    await page.goto('https://creator.xiaohongshu.com/new/note-manager', {
      waitUntil: 'domcontentloaded',
      timeout: 30000,
    });
    await page.waitForTimeout(4000);

    // Scroll down several times to trigger infinite-scroll loading of posted notes
    for (let s = 0; s < 5; s++) {
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      await page.waitForTimeout(1800);
    }

    const payload = {
      fetched_at: new Date().toISOString(),
      platform: 'xiaohongshu_creator',
      home_text_sample: homeDom,
      captured_api_keys: Object.keys(captured),
      captured_apis: captured,
    };

    fs.mkdirSync(path.dirname(path.resolve(outputPath)), { recursive: true });
    fs.writeFileSync(outputPath, JSON.stringify(payload, null, 2), 'utf-8');
    console.log(`✓ 小红书后台原始数据已写入: ${outputPath} (捕获 ${Object.keys(captured).length} 类接口)`);
  } finally {
    await Promise.race([ctx.close().catch(() => {}), new Promise((r) => setTimeout(r, 3000))]);
  }
}

async function main() {
  const args = process.argv.slice(2);
  const cmd = args[0];
  if (cmd === 'login') {
    await interactiveLogin();
  } else if (cmd === 'check-login') {
    const ok = await checkLogin();
    process.exit(ok ? 0 : 1);
  } else if (cmd === 'stats') {
    const outPath = args[1] || 'scratch/xhs_stats_raw.json';
    const headed = args.includes('--headed');
    await fetchStats(outPath, !headed);
  } else {
    console.log('Usage: node xhs_stats_fetcher.js <login|check-login|stats> [output.json] [--headed]');
    process.exit(1);
  }
}

main().catch((err) => {
  console.error('❌ 执行失败:', err.message);
  process.exit(1);
});
