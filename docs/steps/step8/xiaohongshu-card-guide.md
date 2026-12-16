# 小红书卡片指南

本文件定义 Step 8。使用 `guizang-social-card-skill`，基于 `article.md`、`xiaohongshu-strategy.json`、公众号封面和正文配图生成 1080×1440（3:4）卡片。

正式输出：

```text
小红书卡片-{01-N}.png
```

检查记录：

```text
xiaohongshu-card-check.json
```

## 内容一致性与爆款首图

- 封面必须围绕策略中的 `primary_keyword` 和 `content_angle`，但不得复制公众号标题。
- 标题使用读者会问的一句话，主图直接呈现被问到的对象或关系。
- 卡片只使用字幕、`article.md` 和 `article.plan.md` 中已有事实，不使用热点搜索结果补充事实。
- **严禁主页与跨平台引导文字（防审核拦截）**：所有卡片页面（包括首图及尾页底部导流条/footer）**严禁出现**“主页”“主页有详情”“主页长文”“点击主页阅读”“同名长文”“完整版在主页”“移步主页”“公众号”“微信”“私信”或任何引导跳转至其他平台/主页的文字。尾页底部收尾栏统一改为本篇笔记内部的实用行动提示或评论区互动提问（如“收藏备用 · 评论区聊聊你的日常习惯”），不得制造向主页或站外跳转的按钮或提示。
- `小红书卡片-01.png` 固定为首图，**强制执行“首图必须含图”与“自然杂志美学”铁律，严禁交付任何纯文字/纯数字封面，严禁使用科幻发光浮夸插图**。
- 根据素材选实物特写、对照或极简图解。允许题目与大图占满首屏。胶囊、浮层、数据柱只在能帮助回答题目时使用；数据须在字幕中逐项有据。

## 视觉系统

- 默认使用 `Editorial Magazine x E-ink`，一套卡片只用一种色盘与视觉系统。
- 每页必须有可感知的纸张底色、纸纹和弱墨晕/等高线层，不得交付纯白或单一扁平底色。
- 首图背景强于正文；正文页降低背景对比度，不能干扰数字和小字。
- 健康研究/数据类优先 `Indigo Porcelain`，饮食/生活方式优先 `Forest Ink`，中性科普优先 `Ink Classic`。
- 正文信息图用 `object-fit:contain`，不得为了塞进单页把字体缩小到手机不可读。

## 固定画布门禁

- 所有 PNG 必须为 1080×1440。
- 文件从 `01` 连续编号，不得重复图片。
- 主体内容必须为 footer 预留至少 24px 安全间距。
- 正文最小字号、溢出、背景层、标题间距和画布密度必须在截图前用程序测量。
- 首图另做一次 AI 视觉复查：缩略图醒目、标题一眼读懂、无无意义大空白、主视觉支持标题、背景不影响阅读。

## 检查记录契约

`xiaohongshu-card-check.json` 必须记录全部页面：

```json
{
  "schema_version": 1,
  "pages": [
    {
      "file": "小红书卡片-01.png",
      "width": 1080,
      "height": 1440,
      "overflow": false,
      "min_font_px": 28,
      "footer_gap_px": 24,
      "background_layer": true
    }
  ],
  "cover_review": {
    "reviewed": true,
    "thumbnail_clear": true,
    "title_clear": true,
    "meaningful_visual": true,
    "no_dead_space": true,
    "background_supports_reading": true
  }
}
```

程序报告与实际 PNG 文件名、尺寸必须完全一致。不得手工填写通过结果来替代真实测量。

## 模板化渲染工具（推荐，V4 清爽医学插画 + 防截断引擎）

可直接使用参数化渲染脚本 `scripts/render_xhs_cards.py`，支持 `warm-academic`（清爽医学插画默认首选）、`forest-ink`、`midnight-bio`、`graphite-kinetic` 四套主题色系与全部动态版式：
- **首图优先**：`cover-sticker` + `surface: "light"`（暖米底色与卡通医学插画无缝融合，`object-fit: contain` 完整展示人物手脚与脸部零截断，配合 `sticker_side: "left"` 避开主体 + 底部高对比主标，彻底告别 AI 假人与跨比例截断）；必要时先裁剪插画多余空白边距再传入；
- **内页优先**：`data-dashboard`（双巨型数字 KPI 卡 + 彩色比例横向柱状图 + 结论条）、`photo-params` + `surface: "light"`（浅粉/浅绿完整 `contain` 正反插画对照，角标置底留足间距不压脚 + 2×2 黄金参数卡 + 警示条）；辅以 `timeline` / `checklist` / `matrix` / `contrast` 自由搭配。

渲染前自动拦截主页/跨平台引流词，采用 Playwright Chrome 高视口 `clip` 截图输出精确 1080×1440 PNG，并自动写入真实 DOM 测量的 `xiaohongshu-card-check.json`：

```bash
python3 scripts/render_xhs_cards.py --example  # 查看配置 schema
python3 scripts/render_xhs_cards.py <cards-spec.json> --out-dir articles/<YYYYMMDD-HHMMSS>
```

渲染后需人工或视觉核验首图（再更新 `cover_review` 字段），随后运行：

```bash
python3 scripts/validate_workflow.py cards articles/<YYYYMMDD-HHMMSS>
python3 scripts/validate_workflow.py card-ocr articles/<YYYYMMDD-HHMMSS>
python3 scripts/validate_workflow.py xhs-card-check articles/<YYYYMMDD-HHMMSS>
python3 scripts/workflow_state.py pass articles/<YYYYMMDD-HHMMSS> step_8
```

临时 HTML、JS、截图脚本和 debug 文件在本步骤完成后删除。
