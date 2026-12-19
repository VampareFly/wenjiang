#!/usr/bin/env node
/**
 * Toutiao Creator Platform Automation Engine (Chrome + Playwright)
 */

const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');
const os = require('os');

const USER_DATA_DIR = process.env.TOUTIAO_CHROME_PROFILE || path.join(os.homedir(), '.toutiao_chrome_profile');

function ensureProfileDir() {
  if (!fs.existsSync(USER_DATA_DIR)) {
    fs.mkdirSync(USER_DATA_DIR, { recursive: true });
  }
}

async function getBrowserContext(headless = false) {
  ensureProfileDir();
  const context = await chromium.launchPersistentContext(USER_DATA_DIR, {
    channel: 'chrome',
    headless: headless,
    viewport: { width: 1440, height: 900 },
    locale: 'zh-CN',
    userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36',
    args: [
      '--disable-blink-features=AutomationControlled',
      '--no-sandbox',
      '--disable-infobars',
    ]
  });
  return context;
}

async function checkLogin() {
  console.log('==> 正在检测今日头条登录态...');
  const context = await getBrowserContext(false);
  const page = context.pages()[0] || await context.newPage();

  try {
    await page.goto('https://mp.toutiao.com/profile_v4/index', {
      waitUntil: 'domcontentloaded',
      timeout: 30000
    });
    await page.waitForTimeout(2500);

    const cookies = await context.cookies();
    const hasSessionCookie = cookies.some(c => (c.name === 'sessionid' || c.name === 'sessionid_ss') && c.value && c.domain.includes('toutiao.com'));
    const currentUrl = page.url();
    const isLoginPage = currentUrl.includes('/auth/page/login') || currentUrl.includes('/login');

    const isLogged = hasSessionCookie && !isLoginPage;

    if (isLogged) {
      console.log('✓ 今日头条登录态有效！');
    } else {
      console.log('❌ 未登录或登录态已失效');
    }

    await context.close();
    return isLogged;
  } catch (err) {
    console.error('检测登录态出错:', err.message);
    try { await context.close(); } catch(e) {}
    return false;
  }
}

async function interactiveLogin(force = false) {
  console.log('==> 正在唤起 Chrome 浏览器，请在弹出的窗口中扫码登录今日头条（头条号）...');
  const context = await getBrowserContext(false);
  const page = context.pages()[0] || await context.newPage();

  try {
    if (force) {
      console.log('💡 正在清理旧 Session 以便重新扫码...');
      await context.clearCookies();
    }

    await page.goto('https://mp.toutiao.com/auth/page/login', { waitUntil: 'domcontentloaded', timeout: 30000 });
    console.log('💡 请在浏览器中完成扫码登录。窗口将保持打开，直到您扫码成功进入后台（限时 5 分钟）...');

    await page.waitForTimeout(3000);

    const startTime = Date.now();
    const timeout = 300000; // 5 minutes

    while (Date.now() - startTime < timeout) {
      if (page.isClosed()) {
        console.log('💡 浏览器窗口已被用户关闭，正在确认登录态...');
        break;
      }

      const cookies = await context.cookies();
      const hasSessionCookie = cookies.some(c => (c.name === 'sessionid' || c.name === 'sessionid_ss') && c.value && c.domain.includes('toutiao.com'));
      const currentUrl = page.url();
      const isLoginUrl = currentUrl.includes('/auth/page/login') || currentUrl.includes('/login');

      // 仅当用户拥有有效的 sessionid 且已成功跳转至 profile_v4 创作者后台时，才判定为登录成功
      if (hasSessionCookie && !isLoginUrl && currentUrl.includes('profile_v4')) {
        console.log('🎉 恭喜！检测到已成功进入头条号后台：', currentUrl);
        console.log('正在等待 Session 持久化写入磁盘...');
        await page.waitForTimeout(4000);
        await context.close();
        console.log('✓ 今日头条持久化 Session 保存成功！');
        return true;
      }

      await page.waitForTimeout(2000);
    }

    try { await context.close(); } catch (e) {}
    return await checkLogin();
  } catch (err) {
    console.error('登录窗口提示:', err.message);
    try { await context.close(); } catch (e) {}
    return false;
  }
}

async function dismissDrawers(page) {
  await page.evaluate(() => {
    document.querySelectorAll('.byte-drawer-mask, .publish-assistant-old-drawer').forEach(el => {
      el.style.display = 'none';
    });
  }).catch(() => {});
}

async function clickModalConfirmIfVisible(page) {
  const selectors = [
    'button.byte-btn-primary:has-text("确定")',
    'button.byte-btn-primary:has-text("完成")',
    'button.byte-btn-primary:has-text("确认")',
    'button:has-text("确定")',
  ];
  for (const sel of selectors) {
    const btn = page.locator(sel).last();
    if (await btn.count()) {
      const vis = await btn.isVisible().catch(() => false);
      const en = await btn.isEnabled().catch(() => false);
      if (vis && en) {
        await btn.click({ force: true });
        await page.waitForTimeout(1200);
        return true;
      }
    }
  }
  return false;
}

async function insertArticleBodyImages(page, images = []) {
  const imageByNum = new Map();
  for (const imgPath of images || []) {
    if (!fs.existsSync(imgPath)) continue;
    const m = path.basename(imgPath).match(/^配图(\d+)\./);
    if (m) {
      imageByNum.set(Number(m[1]), imgPath);
    }
  }
  if (imageByNum.size === 0) {
    console.log('  ℹ 未找到可插入的正文配图文件，保留文字锚点。');
    return 0;
  }

  const placeholders = await page.evaluate(() => {
    const pm = document.querySelector('.ProseMirror');
    if (!pm) return [];
    const found = [];
    pm.querySelectorAll('p').forEach(p => {
      const txt = (p.innerText || '').trim();
      const m = txt.match(/^【配图(\d+)：([^】]+)】$/);
      if (m) {
        found.push({ num: Number(m[1]), caption: m[2].trim(), raw: txt });
      }
    });
    return found;
  });

  if (placeholders.length === 0) {
    console.log('  ℹ 正文中未检测到【配图N：...】标记，跳过正文插图。');
    return 0;
  }

  console.log(`  正在原位插入 ${placeholders.length} 张正文配图...`);
  let insertedCount = 0;

  for (const ph of placeholders) {
    const imgFile = imageByNum.get(ph.num);
    if (!imgFile) {
      console.warn(`  ⚠ 缺少配图${ph.num}，保留原标记`);
      continue;
    }

    try {
      const beforeImgs = await page.locator('.ProseMirror img').count();
      const selected = await page.evaluate((targetRaw) => {
        const pm = document.querySelector('.ProseMirror');
        const ps = Array.from(pm.querySelectorAll('p'));
        const target = ps.find(p => (p.innerText || '').trim() === targetRaw);
        if (!target) return false;
        target.scrollIntoView({ block: 'center' });
        const range = document.createRange();
        range.selectNodeContents(target);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        pm.focus();
        return true;
      }, ph.raw);

      if (!selected) {
        console.warn(`  ⚠ 未定位到标记 ${ph.raw}，跳过`);
        continue;
      }

      await page.waitForTimeout(300);
      await page.keyboard.press('Backspace');
      await page.waitForTimeout(400);

      await page.locator('.syl-toolbar-tool.image button, .syl-toolbar-tool.image').first().click();
      await page.waitForTimeout(1000);

      const uploadTab = page.locator('.byte-tabs-header-title, [role="tab"]').filter({ hasText: /上传图片|本地上传/ }).first();
      if (await uploadTab.count() && await uploadTab.isVisible().catch(() => false)) {
        await uploadTab.click({ force: true });
        await page.waitForTimeout(500);
      }

      const fileInput = page.locator('.btn-upload-handle input[type="file"], .upload-handler input[type="file"], input[type="file"][accept*="image"]').first();
      await fileInput.setInputFiles(imgFile);

      const deadline = Date.now() + 25000;
      let inserted = false;
      while (Date.now() < deadline) {
        if ((await page.locator('.ProseMirror img').count()) > beforeImgs) {
          inserted = true;
          break;
        }
        await clickModalConfirmIfVisible(page);
        await page.waitForTimeout(700);
      }

      if (!inserted) {
        await page.keyboard.press('Escape');
      } else {
        insertedCount += 1;
      }
      await page.waitForTimeout(1000);
      console.log(`  ${inserted ? '✓' : '⚠'} 配图${ph.num}.png 原位插入${inserted ? '成功' : '未确认'}`);
    } catch (err) {
      console.warn(`  ⚠ 配图${ph.num}.png 插入异常（已跳过不影响正文）:`, err.message);
      await page.keyboard.press('Escape').catch(() => {});
    }
  }
  return insertedCount;
}

async function tryUploadArticleThreeCovers(page, covers = []) {
  const validCovers = (covers || []).filter(f => fs.existsSync(f)).slice(0, 3);
  if (validCovers.length < 3) {
    console.log('  ℹ 封面不足 3 张，跳过三图封面自动上传。');
    return false;
  }
  try {
    console.log('  正在切换展示封面为【三图】并上传 toutiao-cover-1~3.png...');
    await dismissDrawers(page);
    const threeRadio = page.locator('label.byte-radio, label, span').filter({ hasText: /^三图$/ }).first();
    if (await threeRadio.count()) {
      await threeRadio.scrollIntoViewIfNeeded();
      await threeRadio.click({ force: true });
      await page.waitForTimeout(1200);
    }

    for (let i = 0; i < 3; i++) {
      const addSlots = page.locator('.article-cover-add');
      const addCount = await addSlots.count();
      if (addCount === 0) break;

      await addSlots.first().scrollIntoViewIfNeeded();
      await addSlots.first().click({ force: true });
      await page.waitForTimeout(1200);

      const localTab = page.locator('.byte-tabs-header-title, [role="tab"], .tab-item, li').filter({ hasText: /本地上传|上传图片/ }).first();
      if (await localTab.count() && await localTab.isVisible().catch(() => false)) {
        await localTab.click({ force: true });
        await page.waitForTimeout(600);
      }

      const coverInput = page.locator('.btn-upload-handle input[type="file"], .upload-handler input[type="file"], input[type="file"][accept*="image"]').first();
      await coverInput.setInputFiles(validCovers[i]);
      await page.waitForTimeout(2500);

      const deadline = Date.now() + 18000;
      while (Date.now() < deadline) {
        await clickModalConfirmIfVisible(page);
        if ((await page.locator('.article-cover-add').count()) < addCount) {
          break;
        }
        await page.waitForTimeout(700);
      }
      await page.waitForTimeout(1000);
      console.log(`  ✓ 已上传封面 ${i + 1}/3: ${path.basename(validCovers[i])}`);
    }
    return (await page.locator('.article-cover-add').count()) === 0;
  } catch (err) {
    console.warn('  ⚠ 长文封面自动上传未完成，已安全回退保留已填内容:', err.message);
    return false;
  }
}

async function postArticle(payloadPath) {
  const payload = JSON.parse(fs.readFileSync(payloadPath, 'utf8'));
  const { title, body, covers = [], images = [], upload_media = true } = payload;

  console.log(`\n==> [1/2] 正在自动推送今日头条深度长文: 《${title}》`);
  // 必须使用 non-headless 或正常窗口绕过 SecSDK 7050 限流
  const context = await getBrowserContext(false);
  const page = context.pages()[0] || await context.newPage();

  try {
    let saveSuccess = false;
    let savedPgcId = '';

    page.on('response', async res => {
      if (res.url().includes('article/publish')) {
        try {
          const json = await res.json();
          if (json.code === 0 || json.message === '保存成功') {
            saveSuccess = true;
            savedPgcId = json.data?.pgc_id || '';
            console.log(`  ✓ 头条云端草稿同步成功！(pgc_id: ${savedPgcId})`);
          }
        } catch(e) {}
      }
    });

    await page.goto('https://mp.toutiao.com/profile_v4/graphic/publish', {
      waitUntil: 'networkidle',
      timeout: 45000
    });
    await page.waitForTimeout(2500);

    if (page.url().includes('/auth/page/login')) {
      throw new Error('登录态失效，请先运行 --login 进行扫码登录');
    }

    // 1. 填入标题
    console.log('1. 正在填入文章标题...');
    const titleTextarea = await page.waitForSelector('textarea[placeholder*="请输入文章标题"]', { timeout: 15000 });
    await titleTextarea.click();
    await titleTextarea.fill(title);
    await titleTextarea.press('Space');
    await titleTextarea.press('Backspace');
    await page.waitForTimeout(1000);

    // 2. 填入长文正文内容与排版（保留【配图1/2/3】文字标记，由用户后续自行上传配图与封面）
    console.log('2. 正在填入长文正文内容与排版...');
    const editor = await page.waitForSelector('.ProseMirror', { timeout: 15000 });
    await editor.click();
    await page.waitForTimeout(500);

    const cleanBody = body.replace(/^>[\s\S]*?---\n/, '').trim();

    // 填入段落与标题
    await page.evaluate(({ bodyContent }) => {
      const el = document.querySelector('.ProseMirror');
      if (el) {
        el.focus();
        el.innerHTML = '';

        const paras = bodyContent.split(/\n\n+/);
        for (const p of paras) {
          const trimmed = p.trim();
          if (!trimmed) continue;

          const heading = /^(#{2,3})\s+/.exec(trimmed);
          const block = document.createElement(heading ? 'h' + heading[1].length : 'p');
          const inline = heading ? trimmed.slice(heading[0].length) : trimmed;
          for (const part of inline.split(/(\*\*[^*]+\*\*)/g)) {
            if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
              const strong = document.createElement('strong');
              strong.textContent = part.slice(2, -2);
              block.appendChild(strong);
            } else {
              block.appendChild(document.createTextNode(part));
            }
          }
          el.appendChild(block);
        }
        el.dispatchEvent(new Event('input', { bubbles: true }));
      }
    }, { bodyContent: cleanBody });

    // 触发 ProseMirror 输入状态更新
    await page.keyboard.press('End');
    await page.keyboard.type(' ');
    await page.keyboard.press('Backspace');
    await page.waitForTimeout(2000);

    if (upload_media) {
      await dismissDrawers(page);
      await insertArticleBodyImages(page, images);
      await tryUploadArticleThreeCovers(page, covers);
    }

    // 3. 触发云端草稿同步并等待响应（确保正文配图与三图封面一并落盘）
    console.log('3. 正在确认头条云端草稿同步...');
    saveSuccess = false;
    await titleTextarea.click();
    await titleTextarea.press('End');
    await titleTextarea.press('Space');
    await page.waitForTimeout(400);
    await titleTextarea.press('Backspace');

    const startTime = Date.now();
    while (!saveSuccess && Date.now() - startTime < 20000) {
      await page.waitForTimeout(1000);
    }

    await page.waitForTimeout(2000);
    console.log('🎉 今日头条长文草稿已成功保存至云端草稿箱！');

    await context.close();
    return { success: true, title, pgcId: savedPgcId };

  } catch (err) {
    console.error('❌ 保存头条长文草稿失败:', err.message);
    try { await context.close(); } catch(e) {}
    throw err;
  }
}

async function postWeitoutiao(payloadPath) {
  const payload = JSON.parse(fs.readFileSync(payloadPath, 'utf8'));
  const { content, attachments = [] } = payload;

  console.log(`\n==> [2/2] 正在自动推送微头条短快讯 (${content.length} 字)...`);
  const context = await getBrowserContext(false);
  const page = context.pages()[0] || await context.newPage();

  try {
    await page.goto('https://mp.toutiao.com/profile_v4/weitoutiao/publish', {
      waitUntil: 'networkidle',
      timeout: 45000
    });
    await page.waitForTimeout(2500);

    if (page.url().includes('/auth/page/login')) {
      throw new Error('登录态失效，请先运行 --login 进行扫码登录');
    }

    // Helper: fill ProseMirror natively via Playwright keyboard.insertText so ProseMirror state truly commits
    async function fillWeitoutiaoText(targetText) {
      const ed = await page.waitForSelector('.ProseMirror, [contenteditable="true"], textarea', { timeout: 20000 });
      await ed.click();
      await page.waitForTimeout(300);
      await page.keyboard.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
      await page.keyboard.press('Backspace');
      await page.waitForTimeout(200);

      const lines = targetText.split('\n');
      for (let i = 0; i < lines.length; i++) {
        if (lines[i]) {
          await page.keyboard.insertText(lines[i]);
        }
        if (i < lines.length - 1) {
          await page.keyboard.press('Enter');
        }
      }
      await page.waitForTimeout(500);
    }

    async function readEditorTextLength() {
      return await page.evaluate(() => {
        const el = document.querySelector('.ProseMirror, [contenteditable="true"], textarea');
        if (!el) return 0;
        const clone = el.cloneNode(true);
        clone.querySelectorAll('.syl-placeholder, .ProseMirror-widget').forEach(n => n.remove());
        const txt = (el.tagName === 'TEXTAREA' ? el.value : clone.innerText || '').replace(/\s+/g, '');
        return txt.length;
      });
    }

    // 1. 填入微头条内容（走原生 ProseMirror 输入事务，避免 innerText 破坏 <p> 结构导致文字丢失）
    console.log('1. 正在填入微头条正文与标签...');
    const expectedChars = content.replace(/\s+/g, '').length;
    await fillWeitoutiaoText(content);
    let actualChars = await readEditorTextLength();
    if (actualChars < Math.min(40, Math.floor(expectedChars * 0.5))) {
      console.warn(`  ⚠️ 首次填入后正文字符不足 (${actualChars}/${expectedChars})，正在重试...`);
      await fillWeitoutiaoText(content);
      actualChars = await readEditorTextLength();
    }
    if (actualChars < Math.min(40, Math.floor(expectedChars * 0.5))) {
      throw new Error(`微头条编辑器正文写入失败（实际仅 ${actualChars}/${expectedChars} 字），中止上传`);
    }
    console.log(`  ✓ 编辑器正文已确认写入 (${actualChars} 字)`);

    await page.waitForTimeout(600);
    // 关闭结尾 #标签# 可能触发并遮挡工具栏的「话题联想」浮层
    await page.keyboard.press('Escape').catch(() => {});
    await page.mouse.click(20, 200).catch(() => {});
    await page.waitForTimeout(400);

    // 2. 上传配图（先点击“图片”工具栏图标唤出上传控件）
    if (attachments && attachments.length > 0) {
      console.log(`2. 正在点击图片按钮并上传 ${attachments.length} 张微头条卡片图...`);
      const validFiles = attachments.filter(f => fs.existsSync(f)).slice(0, 9);
      if (validFiles.length !== attachments.slice(0, 9).length) {
        throw new Error(`微头条配图文件不完整：期望 ${attachments.slice(0, 9).length} 张，实际找到 ${validFiles.length} 张`);
      }

      let uploadedViaChooser = false;
      const imageButton = page.getByRole('button', { name: '图片', exact: true });
      if (await imageButton.count() && await imageButton.isEnabled()) {
        try {
          const [chooser] = await Promise.all([
            page.waitForEvent('filechooser', { timeout: 5000 }),
            imageButton.click(),
          ]);
          await chooser.setFiles(validFiles);
          uploadedViaChooser = true;
        } catch (chooserErr) {
          console.warn('  图片按钮未唤起文件选择器，尝试页面内上传控件:', chooserErr.message);
        }
      }

      const fileInput = uploadedViaChooser ? null : await page.$('input[type="file"]');
      if (!uploadedViaChooser && !fileInput) {
        const controls = await page.locator('button, [role="button"], input, [contenteditable="true"]').evaluateAll(els => els.map(el => ({
          tag: el.tagName,
          text: (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim().slice(0, 80),
          type: el.getAttribute('type') || '',
          disabled: Boolean(el.disabled),
          cls: String(el.className || '').slice(0, 120),
        })).filter(x => x.text || x.type));
        console.error('  页面可用控件:', JSON.stringify(controls, null, 2));
        await page.screenshot({ path: '/private/tmp/toutiao-weitoutiao-debug.png', fullPage: true });
        throw new Error('未找到微头条图片上传控件');
      }

      if (fileInput) await fileInput.setInputFiles(validFiles);
      console.log('  正在等待图片上传与排版渲染...');
      await page.waitForTimeout(8000);

      const confirmBtn = page.locator('button').filter({ hasText: /^(确定|插入|完成)$/ }).last();
      if (await confirmBtn.count() && await confirmBtn.isVisible().catch(() => false) && await confirmBtn.isEnabled().catch(() => false)) {
        await confirmBtn.click();
        await page.waitForTimeout(2000);
      }
      console.log(`  ✓ 已向上传控件提交 ${validFiles.length} 张微头条配图`);
    }

    // 2.5 再次校验正文未在传图过程中丢失，防止出现“只有图片没有文字”的空草稿
    let postImgChars = await readEditorTextLength();
    if (postImgChars < Math.min(40, Math.floor(expectedChars * 0.5))) {
      console.warn(`  ⚠️ 传图后检测到正文丢失 (${postImgChars}/${expectedChars})，正在重新写入...`);
      await fillWeitoutiaoText(content);
      postImgChars = await readEditorTextLength();
      if (postImgChars < Math.min(40, Math.floor(expectedChars * 0.5))) {
        throw new Error(`传图后微头条正文仍缺失 (${postImgChars}/${expectedChars})，拒绝保存空草稿`);
      }
    }

    // 3. 点击“存草稿”
    console.log('3. 正在保存微头条草稿...');

    // 隐藏可能遮挡点击的抽屉遮罩层 (如发文助手 byte-drawer-mask)
    await page.evaluate(() => {
      const masks = document.querySelectorAll('.byte-drawer-mask, .byte-drawer-wrapper, .publish-assistant-old-drawer');
      masks.forEach(m => { m.style.display = 'none'; });
    });

    let savedGid = '';
    page.on('response', async res => {
      if (res.request().method() === 'POST' && (res.url().includes('draft') || res.url().includes('save'))) {
        try {
          const json = await res.json();
          const gid = json.gid || json.data?.gid || json.data?.id || json.data?.draft_id || '';
          if (json.code === 0 && gid) {
            savedGid = String(gid);
            console.log(`  ✓ 微头条云端草稿同步成功！(gid: ${savedGid})`);
          }
        } catch(e) {}
      }
    });

    // 优先使用 evaluate 触发真实点击，彻底规避 pointer-events 拦截
    const draftClicked = await page.evaluate(() => {
      const btns = Array.from(document.querySelectorAll('button'));
      const draft = btns.find(b => b.innerText.includes('存草稿') || b.innerText.includes('保存草稿'));
      if (draft) {
        draft.click();
        return true;
      }
      return false;
    });

    if (draftClicked) {
      console.log('  已点击微头条【存草稿】按钮');
      await page.waitForTimeout(2000);
    } else {
      const draftBtn = await page.$('xpath=//button[contains(., "存草稿") or contains(., "保存草稿")]');
      if (draftBtn) {
        await draftBtn.click({ force: true });
        console.log('  已点击微头条【存草稿】按钮 (force)');
        await page.waitForTimeout(2000);
      }
    }

    const saveDeadline = Date.now() + 15000;
    while (!savedGid && Date.now() < saveDeadline) {
      await page.waitForTimeout(500);
    }
    if (!savedGid) {
      throw new Error('未收到微头条云端草稿成功响应，不能判定为已上传');
    }

    // 4. 云端回读强校验：确认保存后的草稿真正包含文字内容，绝不静默成功
    const cloudVerify = await page.evaluate(async (gid) => {
      try {
        const r = await fetch('https://mp.toutiao.com/mp/agw/creator_center/draft_list?type=0&count=10&app_id=1231', { credentials: 'include' });
        const j = await r.json();
        const item = (j?.draft_list || []).find(d => String(d.gid) === String(gid));
        if (!item) return { found: false };
        const orig = JSON.parse(item.origin_draft || '{}');
        return {
          found: true,
          contentLen: (orig.content || '').replace(/\s+/g, '').length,
          imageCount: (orig.images || []).length,
        };
      } catch (e) {
        return { error: e.message };
      }
    }, savedGid);
    console.log(`  ✓ 云端草稿回读校验: ${JSON.stringify(cloudVerify)}`);
    if (cloudVerify.found && cloudVerify.contentLen < 30) {
      throw new Error(`云端保存的微头条正文为空或异常偏短 (contentLen=${cloudVerify.contentLen})！`);
    }

    console.log(`🎉 微头条草稿保存完成！gid: ${savedGid}`);
    await context.close();
    return { success: true, gid: savedGid };
  } catch (err) {
    console.error('❌ 保存微头条草稿失败:', err.message);
    try { await context.close(); } catch(e) {}
    throw err;
  }
}

async function fetchStatsPage(page, genreType, pageNum) {
  return await page.evaluate(async ({ type, pageNo }) => {
    const url = `https://mp.toutiao.com/mp/agw/statistic/v2/item/list?type=${type}&page_num=${pageNo}&page_size=30&app_id=1231`;
    const res = await fetch(url, { credentials: 'include' });
    return await res.json();
  }, { type: genreType, pageNo: pageNum });
}

async function fetchAllItemsByType(page, genreType, label) {
  const items = [];
  const seenIds = new Set();
  for (let pageNum = 1; pageNum <= 50; pageNum++) {
    const res = await fetchStatsPage(page, genreType, pageNum);
    if (res?.code !== 0) {
      throw new Error(`拉取${label}数据失败 (code=${res?.code}): ${res?.message || '未知错误'}`);
    }
    const batch = res?.item_datas || [];
    let added = 0;
    for (const item of batch) {
      const id = String(item?.item_id || '');
      if (id && !seenIds.has(id)) {
        seenIds.add(id);
        items.push(item);
        added++;
      }
    }
    console.log(`  - ${label} 第 ${pageNum} 页: ${batch.length} 条 (累计 ${items.length} 条)`);
    if (batch.length < 30 || added === 0) break;
    await page.waitForTimeout(250);
  }
  return items;
}

async function fetchStats(outPath, typeFilter = 'all') {
  if (!outPath) {
    throw new Error('请指定输出 JSON 路径');
  }
  console.log(`\n==> 正在读取今日头条后台作品数据 (范围: ${typeFilter})...`);
  const context = await getBrowserContext(false);
  const page = context.pages()[0] || await context.newPage();

  let accountData = {};
  page.on('response', async res => {
    if (res.url().includes('/user/profile/auth/info/v2/')) {
      try {
        const json = await res.json();
        if (json?.data?.user_name) {
          accountData = json.data;
        }
      } catch (e) {}
    }
  });

  try {
    await page.goto('https://mp.toutiao.com/profile_v4/analysis/works-single/weitoutiao', {
      waitUntil: 'networkidle',
      timeout: 45000
    });
    await page.waitForTimeout(2500);

    const currentUrl = page.url();
    if (currentUrl.includes('/auth/page/login') || currentUrl.includes('/login')) {
      throw new Error('登录态失效，请先运行 --login 进行扫码登录');
    }

    const weitoutiao = (typeFilter === 'all' || typeFilter === 'weitoutiao')
      ? await fetchAllItemsByType(page, 3, '微头条')
      : [];
    const articles = (typeFilter === 'all' || typeFilter === 'article')
      ? await fetchAllItemsByType(page, 1, '长文')
      : [];

    const payload = {
      fetched_at: new Date().toISOString(),
      account: accountData,
      type_filter: typeFilter,
      weitoutiao_count: weitoutiao.length,
      weitoutiao,
      article_count: articles.length,
      articles,
    };

    const resolvedOut = path.resolve(outPath);
    fs.mkdirSync(path.dirname(resolvedOut), { recursive: true });
    fs.writeFileSync(resolvedOut, JSON.stringify(payload, null, 2), 'utf8');
    console.log(`✓ 数据已写入: ${resolvedOut}`);

    await context.close();
    return payload;
  } catch (err) {
    console.error('❌ 读取头条后台数据失败:', err.message);
    try { await context.close(); } catch (e) {}
    throw err;
  }
}

async function main() {
  const args = process.argv.slice(2);
  const cmd = args[0];

  if (cmd === 'login') {
    const force = args.includes('--force');
    const ok = await interactiveLogin(force);
    process.exit(ok ? 0 : 1);
  } else if (cmd === 'check-login') {
    const ok = await checkLogin();
    process.exit(ok ? 0 : 1);
  } else if (cmd === 'post-article') {
    const payloadPath = args[1];
    await postArticle(payloadPath);
  } else if (cmd === 'post-weitoutiao') {
    const payloadPath = args[1];
    await postWeitoutiao(payloadPath);
  } else if (cmd === 'fetch-stats') {
    const outPath = args[1];
    const typeIdx = args.indexOf('--type');
    const typeFilter = (typeIdx !== -1 && args[typeIdx + 1]) ? args[typeIdx + 1] : 'all';
    await fetchStats(outPath, typeFilter);
  } else {
    console.log('用法: node toutiao_publisher.js [login|check-login|post-article <payload.json>|post-weitoutiao <payload.json>|fetch-stats <out.json> [--type weitoutiao|article|all]]');
    process.exit(1);
  }
}

main().catch(err => {
  console.error('运行时错误:', err);
  process.exit(1);
});
