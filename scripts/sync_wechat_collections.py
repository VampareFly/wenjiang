#!/usr/bin/env python3
"""Sync newly published WeChat Official Account articles into the 4 unified collections and notify Feishu."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from notify_feishu import (  # noqa: E402
    classify_collection,
    load_feishu_config,
    send_feishu_card,
    send_macos_notification,
)

CANONICAL_TO_WX_ALIASES = {
    "中老年排尿与盆底自查": ("中老年排尿与盆底自查", "排尿与盆底"),
    "5分钟居家护关节": ("5 分钟居家护关节", "5分钟居家护关节", "护关节"),
    "50岁+稳糖与餐桌营养": ("50 岁+ 稳糖与餐桌营养", "50岁+稳糖与餐桌营养", "稳糖与餐桌营养"),
    "睡眠节律与日常自查": ("睡眠节律与日常自查", "睡眠节律"),
}


def run_osascript(script: str, timeout: int = 60) -> str:
    p = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"osascript failed: {p.stderr.strip()}")
    return p.stdout.strip()


def find_wechat_tab() -> tuple[int, int, str]:
    """Return (window_index, tab_index, token) for an open logged-in mp.weixin.qq.com Chrome tab."""
    raw = run_osascript(
        '''
        tell application "Google Chrome"
          repeat with wi from 1 to (count of windows)
            repeat with ti from 1 to (count of tabs of window wi)
              set u to URL of tab ti of window wi
              if u contains "mp.weixin.qq.com" and u contains "token=" then
                return (wi as text) & "|" & (ti as text) & "|" & u
              end if
            end repeat
          end repeat
          return "NONE"
        end tell
        '''
    )
    if raw == "NONE" or "|" not in raw:
        raise RuntimeError("未在 Chrome 中找到已登录的微信公众号后台标签页（mp.weixin.qq.com），请先保持公众号后台打开。")
    wi_s, ti_s, url = raw.split("|", 2)
    import re
    m = re.search(r"token=(\d+)", url)
    if not m:
        raise RuntimeError(f"无法从公众号标签页提取 token: {url}")
    return int(wi_s), int(ti_s), m.group(1)


def exec_js_in_tab(win_idx: int, tab_idx: int, js_code: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js_code)
        js_path = f.name
    try:
        return run_osascript(
            f'''
            set jsCode to read POSIX file "{js_path}" as «class utf8»
            tell application "Google Chrome"
              return (execute tab {tab_idx} of window {win_idx} javascript jsCode)
            end tell
            '''
        )
    finally:
        Path(js_path).unlink(missing_ok=True)


def fetch_albums_and_recent_articles(win_idx: int, tab_idx: int, token: str, scan_count: int = 40) -> dict:
    js = f"""
    window.__wxSyncData = null;
    (async function() {{
      try {{
        var tok = "{token}";
        var r1 = await fetch('/cgi-bin/appmsgalbummgr?action=list&type=-1&begin=0&count=20&token=' + tok + '&lang=zh_CN&f=json&ajax=1', {{credentials:'include'}});
        var j1 = await r1.json();
        var albums = ((j1.list_resp && j1.list_resp.items) || []).map(function(a) {{
          return {{id: String(a.id), title: a.title, total: a.total || 0}};
        }});
        var articles = [];
        var seen = {{}};
        for (var begin = 0; begin < {scan_count}; begin += 20) {{
          var r2 = await fetch('/cgi-bin/appmsgpublish?sub=list&begin=' + begin + '&count=20&query=&type=101_1&free_publish_type=1&sub_action=list_ex&token=' + tok + '&lang=zh_CN&f=json&ajax=1', {{credentials:'include'}});
          var j2 = await r2.json();
          var pp = JSON.parse(j2.publish_page || '{{}}');
          var plist = pp.publish_list || [];
          if (!plist.length) break;
          for (var i = 0; i < plist.length; i++) {{
            var pi = JSON.parse(plist[i].publish_info || '{{}}');
            var exList = pi.appmsgex || [];
            for (var k = 0; k < exList.length; k++) {{
              var ex = exList[k] || {{}};
              if (ex.item_show_type !== 0) continue; // Only long-form articles can join WeChat article collections
              var title = (ex.title || '').trim();
              if (!title || seen[ex.aid || title]) continue;
              seen[ex.aid || title] = true;
              articles.push({{
                title: title,
                aid: String(ex.aid || ''),
                appmsgid: String(ex.appmsgid || ''),
                itemidx: ex.itemidx || 1,
                create_time: ex.create_time || 0,
                albums: (ex.appmsg_album_infos || []).map(function(x){{ return x.title || ''; }})
              }});
            }}
          }}
        }}
        window.__wxSyncData = JSON.stringify({{ok: true, albums: albums, articles: articles}});
      }} catch(e) {{
        window.__wxSyncData = JSON.stringify({{ok: false, error: e.message}});
      }}
    }})();
    """
    exec_js_in_tab(win_idx, tab_idx, js)
    for _ in range(25):
        time.sleep(0.5)
        res = exec_js_in_tab(win_idx, tab_idx, 'window.__wxSyncData || "WAIT"')
        if res and res != "WAIT" and res != "missing value":
            return json.loads(res)
    raise RuntimeError("读取公众号合集与已发布文章列表超时")


def add_titles_to_album_via_bg_tab(win_idx: int, token: str, album_id: str, titles: list[str]) -> dict:
    """Open the album edit page in a background Chrome tab, add matching titles, publish, and close the tab."""
    edit_url = f"https://mp.weixin.qq.com/cgi-bin/appmsgalbummgr?action=edit&id={album_id}&type=0&token={token}&lang=zh_CN"
    # Open background tab and preserve active tab
    new_tab_idx = int(
        run_osascript(
            f'''
            tell application "Google Chrome"
              set w to window {win_idx}
              set origIdx to active tab index of w
              make new tab at end of tabs of w with properties {{URL:"{edit_url}"}}
              set newIdx to count of tabs of w
              set active tab index of w to origIdx
              return newIdx as text
            end tell
            '''
        )
    )
    try:
        time.sleep(3.5)
        titles_json = json.dumps(titles, ensure_ascii=False)
        js = f"""
        window.__wxAddRes = null;
        (async function() {{
          try {{
            var wanted = {titles_json};
            var added = [];
            var notFound = [];

            function sleep(ms) {{ return new Promise(function(r){{ setTimeout(r, ms); }}); }}
            function clickByText(tagSel, txt) {{
              var els = document.querySelectorAll(tagSel);
              for (var i = 0; i < els.length; i++) {{
                var s = (els[i].innerText || '').trim();
                if (s === txt) {{ els[i].click(); return true; }}
              }}
              return false;
            }}

            if (!clickByText('button, a, span', '添加已有内容')) {{
              window.__wxAddRes = JSON.stringify({{ok: false, error: '未找到「添加已有内容」按钮'}});
              return;
            }}
            await sleep(1800);

            // Pick the visible .publish_dialog modal
            var modal = document.querySelector('.publish_dialog .weui-desktop-dialog') || document.querySelector('.publish_dialog') || document.body;
            var searchInput = modal.querySelector('input[placeholder="输入标题搜索"], input[placeholder*="搜索"], input[type="text"]');

            for (var wi = 0; wi < wanted.length; wi++) {{
              var target = wanted[wi];
              var kw = target.slice(0, 14);
              if (searchInput) {{
                var nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                nativeSetter.call(searchInput, '');
                searchInput.dispatchEvent(new Event('input', {{bubbles: true}}));
                await sleep(200);
                nativeSetter.call(searchInput, kw);
                searchInput.dispatchEvent(new Event('input', {{bubbles: true}}));
                searchInput.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Enter', keyCode: 13, which: 13, bubbles: true}}));
                searchInput.dispatchEvent(new KeyboardEvent('keyup', {{key: 'Enter', keyCode: 13, which: 13, bubbles: true}}));
                var searchBtn = modal.querySelector('.weui-desktop-search__btn, .weui-desktop-form__input-append-in, [class*="search"] button, [class*="search"] i');
                if (searchBtn) searchBtn.click();
                await sleep(1400);
              }}
              var labels = modal.querySelectorAll('.appmsg-list-publish label.weui-desktop-form__check-label, label.weui-desktop-form__check-label');
              var matched = false;
              for (var li = 0; li < labels.length; li++) {{
                var lbl = labels[li];
                var row = lbl.parentElement;
                for (var up = 0; up < 5 && row; up++) {{
                  var rt = (row.innerText || '').trim().replace(/\\s+/g, ' ');
                  if (rt.length >= 10 && rt.length < 260) break;
                  row = row.parentElement;
                }}
                var rtxt = row ? (row.innerText || '').trim().replace(/\\s+/g, ' ') : '';
                if (rtxt.indexOf(target) !== -1 || rtxt.indexOf(kw) !== -1) {{
                  var cb = lbl.querySelector('input[type="checkbox"]');
                  if (cb && !cb.checked && !cb.disabled) {{
                    lbl.click();
                    await sleep(300);
                    added.push(target);
                    matched = true;
                    break;
                  }} else if (cb && cb.checked) {{
                    matched = true;
                    break;
                  }}
                }}
              }}
              if (!matched) notFound.push(target);
            }}

            if (added.length > 0) {{
              var okBtns = modal.querySelectorAll('button.weui-desktop-btn_primary, button');
              for (var b = okBtns.length - 1; b >= 0; b--) {{
                var btxt = (okBtns[b].innerText || '').trim();
                if ((btxt === '确定' || btxt === '确认') && okBtns[b].offsetParent !== null) {{
                  okBtns[b].click();
                  break;
                }}
              }}
              await sleep(1500);
              var pubBtns = document.querySelectorAll('button.weui-desktop-btn_primary');
              for (var p = pubBtns.length - 1; p >= 0; p--) {{
                if ((pubBtns[p].innerText || '').trim() === '发布' && pubBtns[p].offsetParent !== null) {{
                  pubBtns[p].click();
                  break;
                }}
              }}
              await sleep(2500);
            }}

            window.__wxAddRes = JSON.stringify({{ok: true, added: added, notFound: notFound}});
          }} catch(e) {{
            window.__wxAddRes = JSON.stringify({{ok: false, error: e.message}});
          }}
        }})();
        """
        exec_js_in_tab(win_idx, new_tab_idx, js)
        for _ in range(40):
            time.sleep(0.5)
            res = exec_js_in_tab(win_idx, new_tab_idx, 'window.__wxAddRes || "WAIT"')
            if res and res != "WAIT" and res != "missing value":
                return json.loads(res)
        return {"ok": False, "error": "操作合集编辑页超时"}
    finally:
        run_osascript(
            f'''
            tell application "Google Chrome"
              if (count of tabs of window {win_idx}) >= {new_tab_idx} then
                close tab {new_tab_idx} of window {win_idx}
              end if
            end tell
            '''
        )


def resolve_album_map(albums: list[dict]) -> dict[str, dict]:
    mapping: dict[str, dict] = {}
    for canonical, aliases in CANONICAL_TO_WX_ALIASES.items():
        for a in albums:
            t = a.get("title", "")
            if any(al in t for al in aliases):
                mapping[canonical] = a
                break
    return mapping


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Auto-sync newly published WeChat articles into collections.")
    parser.add_argument("--scan-count", type=int, default=40, help="How many recent published articles to inspect.")
    parser.add_argument("--dry-run", action="store_true", help="Only report ungrouped articles without editing.")
    parser.add_argument("--push-feishu", action="store_true", help="Send Feishu card notification when articles are added.")
    parser.add_argument("--always-notify", action="store_true", help="Send Feishu card even if 0 new articles needed adding.")
    parser.add_argument("--macos-notify", action="store_true", help="Also show macOS desktop notification.")
    args = parser.parse_args(argv)

    win_idx, tab_idx, token = find_wechat_tab()
    data = fetch_albums_and_recent_articles(win_idx, tab_idx, token, scan_count=args.scan_count)
    if not data.get("ok"):
        print(f"ERROR: {data.get('error')}", file=sys.stderr)
        return 1

    albums = data.get("albums", [])
    articles = data.get("articles", [])
    album_map = resolve_album_map(albums)

    pending: dict[str, list[str]] = {}
    skipped_sensitive: list[str] = []
    for art in articles:
        if art.get("albums"):
            continue
        title = art["title"]
        canonical, is_skip = classify_collection(title)
        if is_skip:
            skipped_sensitive.append(title)
            continue
        if canonical in album_map:
            pending.setdefault(canonical, []).append(title)

    total_pending = sum(len(v) for v in pending.values())
    print(f"Scanned {len(articles)} published articles | ungrouped compliant: {total_pending} | skipped sensitive: {len(skipped_sensitive)}")
    for col, titles in pending.items():
        print(f"  [{col}] ({len(titles)}):")
        for t in titles:
            print(f"    - {t}")

    if args.dry_run:
        return 0

    added_report: dict[str, list[str]] = {}
    failed_report: dict[str, list[str]] = {}
    for canonical, titles in pending.items():
        alb = album_map[canonical]
        res = add_titles_to_album_via_bg_tab(win_idx, token, alb["id"], titles)
        if res.get("ok"):
            if res.get("added"):
                added_report[alb["title"]] = res["added"]
            if res.get("notFound"):
                failed_report[alb["title"]] = res["notFound"]
        else:
            print(f"WARN [{alb['title']}]: {res.get('error')}", file=sys.stderr)
            failed_report[alb["title"]] = titles

    # Refresh final album counts
    refreshed = fetch_albums_and_recent_articles(win_idx, tab_idx, token, scan_count=10)
    final_albums = refreshed.get("albums", albums) if refreshed.get("ok") else albums
    total_added = sum(len(v) for v in added_report.values())

    print(f"Done: added {total_added} articles across {len(added_report)} collections.")
    if args.push_feishu and (total_added > 0 or args.always_notify):
        webhook_url, secret = load_feishu_config()
        if not webhook_url:
            print("WARN: FEISHU_WEBHOOK_URL 未配置，跳过飞书通知", file=sys.stderr)
            return 0
        now_str = time.strftime("%Y-%m-%d %H:%M")
        lines = [f"**同步时间**：{now_str}", ""]
        if total_added > 0:
            lines.append(f"✅ **本次已自动将 {total_added} 篇新发布公众号文章加入对应合集**：")
            for col_name, tlist in added_report.items():
                lines.append(f"\n**📂 {col_name}**（+{len(tlist)} 篇）")
                for t in tlist:
                    lines.append(f"- 《{t}》")
        else:
            lines.append("✅ **巡检完成**：近期新发布的合规公众号文章均已在对应合集中，无需补加。")
        if failed_report:
            lines.append("\n⚠️ **未匹配到（可能为贴图或刚发布未同步）**：")
            for col_name, tlist in failed_report.items():
                for t in tlist:
                    lines.append(f"- [{col_name}] 《{t}》")
        lines.append("\n---\n**当前公众号 4 个合集最新集数**：")
        for a in final_albums:
            lines.append(f"- `{a['title']}`：**{a.get('total', 0)} 篇**")
        header = (
            f"食外公众号 · 已自动加入合集（+{total_added} 篇）"
            if total_added > 0
            else "食外公众号 · 合集巡检完成（全部已归位）"
        )
        send_feishu_card(webhook_url, header, "\n".join(lines), template="turquoise", secret=secret)
        print("OK Feishu WeChat collection notification sent.")
        if args.macos_notify:
            send_macos_notification(header, f"已自动将 {total_added} 篇公众号文章加入合集")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
