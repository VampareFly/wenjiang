const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');

const USER_DATA_DIR = path.join(os.homedir(), '.wechat_chrome_profile');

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

function extractToken(url) {
  const m = String(url || '').match(/[?&]token=(\d+)/);
  return m ? m[1] : '';
}

async function checkLogin() {
  console.log('==> 正在检测微信公众号后台登录态...');
  const ctx = await getBrowserContext(true);
  try {
    const page = ctx.pages()[0] || (await ctx.newPage());
    await page.goto('https://mp.weixin.qq.com/', { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(3000);
    const token = extractToken(page.url());
    if (token) {
      console.log(`✓ 微信公众号登录态有效 (token: ${token})`);
      return true;
    }
    console.log('✗ 微信公众号未登录或登录态已过期');
    return false;
  } finally {
    await ctx.close();
  }
}

async function interactiveLogin() {
  console.log('==> 正在打开微信公众平台登录页，请使用微信扫描二维码登录...');
  const ctx = await getBrowserContext(false);
  try {
    const page = ctx.pages()[0] || (await ctx.newPage());
    await page.goto('https://mp.weixin.qq.com/', { waitUntil: 'domcontentloaded', timeout: 30000 });
    const deadline = Date.now() + 180000;
    let token = '';
    while (Date.now() < deadline) {
      token = extractToken(page.url());
      if (token) break;
      await page.waitForTimeout(1000);
    }
    if (!token) {
      throw new Error('等待微信扫码登录超时（180秒）');
    }
    await page.waitForTimeout(2500);
    console.log(`✓ 微信公众号扫码登录成功！(token: ${token})`);
    return true;
  } finally {
    await ctx.close();
  }
}

function fmtDate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

async function fetchStats(outputPath, days = 30, headless = true) {
  console.log(`==> 正在拉取微信公众号后台数据 (近 ${days} 天)...`);
  const ctx = await getBrowserContext(headless);
  const captured = {};

  try {
    const page = ctx.pages()[0] || (await ctx.newPage());

    // Capture relevant JSON XHR responses automatically while navigating
    page.on('response', async (res) => {
      try {
        const url = res.url();
        if (
          !url.includes('mp.weixin.qq.com') ||
          res.status() !== 200
        ) {
          return;
        }
        const ct = (res.headers()['content-type'] || '').toLowerCase();
        if (!ct.includes('json') && !url.includes('f=json') && !url.includes('analysis') && !url.includes('publish')) {
          return;
        }
        const interesting = [
          'appmsganalysis',
          'useranalysis',
          'appmsgpublish',
          'newmasssendpage',
          'datacube',
          'stat',
          'get_appmsg',
          'publish_page',
          'home',
        ];
        if (!interesting.some((k) => url.includes(k))) return;
        const txt = await res.text();
        if (!txt || txt.length < 2) return;
        let parsed = null;
        try {
          parsed = JSON.parse(txt);
        } catch {
          return;
        }
        const key = url.split('?')[0].replace('https://mp.weixin.qq.com/', '') +
          (url.includes('action=') ? ':' + (url.match(/action=([^&]+)/)?.[1] || '') : '') +
          (url.includes('sub=') ? ':' + (url.match(/sub=([^&]+)/)?.[1] || '') : '');
        if (!captured[key]) captured[key] = [];
        if (captured[key].length < 5) {
          captured[key].push({ url: url.replace(/token=\d+/, 'token=***'), data: parsed });
        }
      } catch {
        // ignore transient response read errors
      }
    });

    await page.goto('https://mp.weixin.qq.com/', { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(3000);
    const token = extractToken(page.url());
    if (!token) {
      console.error('❌ 微信公众号登录态已过期，请先运行 --login 扫码登录');
      process.exitCode = 2;
      return;
    }
    console.log(`  ✓ 登录态有效 (token: ${token})`);

    // 1. Read home dashboard summary from DOM + embedded window data
    const homeInfo = await page.evaluate(() => {
      const nickEl = document.querySelector('.weui-desktop-account__nickname, .account_name, [class*="nickname"]');
      const nums = Array.from(document.querySelectorAll('.weui-desktop-data-overview__desc, .weui-desktop-panel__bd, .index_show_area, [class*="overview"]'))
        .map((el) => (el.innerText || '').trim())
        .filter(Boolean)
        .slice(0, 6);
      const wxData = {};
      try {
        if (window.wx && window.wx.cgiData) {
          wxData.nick_name = window.wx.cgiData.nick_name || '';
          wxData.user_name = window.wx.cgiData.user_name || '';
          wxData.total_friend_cnt = window.wx.cgiData.total_friend_cnt;
          wxData.new_friend_cnt = window.wx.cgiData.new_friend_cnt;
        }
      } catch {}
      return {
        nickname: (nickEl && nickEl.innerText ? nickEl.innerText.trim() : '') || wxData.nick_name || '',
        wxData,
        overviewText: nums,
      };
    });

    const endDate = new Date(Date.now() - 86400000);
    const beginDate = new Date(Date.now() - Math.max(7, days) * 86400000);
    const beginStr = fmtDate(beginDate);
    const endStr = fmtDate(endDate);
    const beginTs = Math.floor(beginDate.getTime() / 1000);
    const endTs = Math.floor(endDate.getTime() / 1000);

    // 2. Direct internal JSON API fetches inside authenticated session (modern daily_v2 + publish list)
    const apiResults = await page.evaluate(
      async ({ token, beginStr, endStr, beginTs, endTs }) => {
        const out = {
          useranalysis: null,
          tendency_and_source: null,
          illegal_records: [],
          article_stat_list: [],
          publish_pages: [],
          errors: [],
        };

        async function safeGet(url) {
          try {
            const r = await fetch(url, { credentials: 'include' });
            const text = await r.text();
            try {
              return JSON.parse(text);
            } catch {
              return { _non_json_len: text.length, _snippet: text.slice(0, 300) };
            }
          } catch (e) {
            return { _error: e.message };
          }
        }

        // User growth stats
        out.useranalysis = await safeGet(
          `https://mp.weixin.qq.com/misc/useranalysis?=&begin_date=${beginStr}&end_date=${endStr}&source=99999999&token=${token}&lang=zh_CN&f=json&ajax=1`
        );

        // Modern daily_v2: daily read/share/collect trends + traffic source distribution
        out.tendency_and_source = await safeGet(
          `https://mp.weixin.qq.com/misc/appmsganalysis?begin_timestamp=${beginTs}&end_timestamp=${endTs}&action=get_article_stat_tendency_and_source&token=${token}&lang=zh_CN&f=json&ajax=1`
        );

        // Account violation / illegal record inspection (detect 20002 shadowban risks)
        const illegalRes = await safeGet(
          `https://mp.weixin.qq.com/cgi-bin/illegalrecord?count=20&token=${token}&lang=zh_CN&f=json&ajax=1`
        );
        if (illegalRes && Array.isArray(illegalRes.illegal_record_list)) {
          out.illegal_records = illegalRes.illegal_record_list.map((r) => ({
            id: r.illegal_record_id,
            type: r.illegal_type,
            type_desc: r.illegal_type_desc || '',
            action_desc: r.content_type_desc || '',
            title: r.title || '',
            create_timestamp: r.create_timestamp || 0,
          }));
        }

        // Modern daily_v2: paginated per-article & newspic stats (read_uv, ratio, daily trend)
        let offset = 0;
        for (let pageIdx = 0; pageIdx < 15; pageIdx++) {
          const res = await safeGet(
            `https://mp.weixin.qq.com/misc/appmsganalysis?action=get_article_list&begin_timestamp=${beginTs}&end_timestamp=${endTs}&article_source=9999&offset=${offset}&count=20&token=${token}&lang=zh_CN&f=json&ajax=1`
          );
          const items = (res && res.article_list) || [];
          if (items.length) {
            out.article_stat_list.push(...items);
          }
          const nextOffset = res && typeof res.next_offset === 'number' ? res.next_offset : -1;
          if (!items.length || nextOffset <= offset) break;
          offset = nextOffset;
        }

        // Published list (paginated up to 5 pages = 100 items, covers both articles and newspic)
        for (let pageIdx = 0; pageIdx < 5; pageIdx++) {
          const begin = pageIdx * 20;
          const res = await safeGet(
            `https://mp.weixin.qq.com/cgi-bin/appmsgpublish?sub=list&begin=${begin}&count=20&query=&type=101_1_102_103&show_type=&free_publish_type=1_102_103&sub_action=list_ex&token=${token}&lang=zh_CN&f=json&ajax=1`
          );
          out.publish_pages.push(res);
          let hasMore = false;
          try {
            const pub = typeof res.publish_page === 'string' ? JSON.parse(res.publish_page) : res.publish_page;
            const list = (pub && pub.publish_list) || [];
            if (list.length >= 20) hasMore = true;
          } catch {}
          if (!hasMore) break;
        }

        return out;
      },
      { token, beginStr, endStr, beginTs, endTs }
    );

    // Strip huge base_resp.plugin_tree_json before writing to keep raw JSON compact
    for (const k of ['useranalysis', 'tendency_and_source']) {
      if (apiResults[k] && apiResults[k].base_resp) {
        delete apiResults[k].base_resp.plugin_tree_json;
      }
    }

    const payload = {
      fetched_at: new Date().toISOString(),
      platform: 'wechat_official_account',
      date_range: { begin: beginStr, end: endStr, days },
      account: homeInfo,
      api_results: apiResults,
      captured_xhr_keys: Object.keys(captured),
    };

    fs.mkdirSync(path.dirname(path.resolve(outputPath)), { recursive: true });
    fs.writeFileSync(outputPath, JSON.stringify(payload, null, 2), 'utf-8');
    console.log(`✓ 微信公众号后台原始数据已写入: ${outputPath}`);
  } finally {
    await ctx.close();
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
    const outPath = args[1] || 'scratch/wechat_stats_raw.json';
    const daysIdx = args.indexOf('--days');
    const days = daysIdx >= 0 && args[daysIdx + 1] ? parseInt(args[daysIdx + 1], 10) || 30 : 30;
    const headed = args.includes('--headed');
    await fetchStats(outPath, days, !headed);
  } else {
    console.log('Usage: node wechat_stats_fetcher.js <login|check-login|stats> [output.json] [--days 30] [--headed]');
    process.exit(1);
  }
}

main().catch((err) => {
  console.error('❌ 执行失败:', err.message);
  process.exit(1);
});
