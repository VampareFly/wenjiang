# 图片提示词指南

本文件定义 Step 2 生成 `cover_prompt.md` 时需要遵守的提示词格式、配图标记和安全规范。只有生成文章配图提示词时才需要读取本文件。

---

## cover_prompt.md 格式规范

### 封面与头条三图规格规范

1. **公众号主封面 (`cover.png`)**：
   - 目标比例为 `2.35:1`，推荐输出尺寸为 **`1800×766`**（最低不低于 `900×383`）。
   - 提示词必须包含：`WeChat Official Account article cover, primary crop 2.35:1`。
   - **1:1 朋友圈/聊天卡片安全区（强制）**：核心主体（人物面部或核心食物/器械）必须完整落在画面正中 `1:1` 居中方框内，人物头顶留白 ≥ 15%（严禁切头或紧贴顶边），左右两侧自然延展环境氛围。
   - **主题强关联（防空洞摆拍）**：封面主体必须能让人一眼联想到文章核心痛点或对象，严禁只放空水杯、折叠衬衫等与选题弱相关的抽象静物。
   - 封面优先无文字构图；如果必须有文字，文字要短、清晰，不要靠近画面边缘。
2. **正文配图 (`配图1~N.png`)**：
   - 默认使用横向 `16:9`（推荐 `1600×900` 或 `1920×1080`），按内容类型二选一：
     - **AI 生图**（写实动作对照、生活痛点摄影、复杂人体机制/解剖示意）；
     - **本地高清图解渲染（`scripts/render_infographics.py`）**：纯分流三卡、对比矩阵、节律时间轴、步骤方波图等结构化文字图解优先本地 HTML/Playwright 直出 `1920×1080` PNG（3 秒出图、零错字、零英文残留、缩略图字大清晰）。
3. **今日头条专属爆款三图封面 (`toutiao-cover-1~3.png`)**：
   - 三张均为 16:9。各选一个能回指字幕的具体对象或动作，缩略图并排能辨认三个要点；其中 `toutiao-cover-1.png` 可在微头条混排模式下作为吸睛首图复用，提升信息流点击率。

### 配图标记规范

正文中标记配图位置：

```text
【配图1：光照抑制食欲通路】
【配图2：饥饿素节律】
```

- 编号与 `cover_prompt.md` 中的正文配图 section 一一对应。
- 封面与头条三图不计入正文配图编号。
- `article.md` 中必须包含正文配图标记：`【配图N：标题】`。
- `cover_prompt.md` 中每个正文配图 section 必须与 `article.md` 中的配图标记一一对应。
- 配图编号必须连续，从 `配图1` 开始，不得跳号。
- 配图标题必须完全一致，例如 `article.md` 中的 `【配图1：脂肪膜结构】` 对应 `cover_prompt.md` 中的 `## 【配图1：脂肪膜结构】`。
- 如果 `article.md` 中没有任何正文配图标记，不得进入 Step 4，必须先补充配图标记。

### cover_prompt.md 文件格式

```md
# 本篇视觉锚点（Style Anchor）
- 摄影色温与环境：[如：柔和清晨自然光、暖灰木质现代居家/训练空间]
- 图解统一色盘：[如：暖白底 #FAF7F2 + 翡翠深绿 #1B4931 + 赭石提醒 #B45309 + 深炭灰线条 #1E293B]
- 固定人物形象：[如：40岁左右东亚男性、素色灰绿短袖与深灰运动短裤，整篇插图人物造型与线宽保持一致]

---

# 封面图提示词

## 英文提示词（Gemini 首选 / Codex 兜底）
[英文提示词，适合公众号封面 2.35:1 主裁剪，居中 1:1 安全区完整、头顶留白 ≥ 15%]

## 中文说明
[关键元素、风格、氛围说明]

---

## 【配图1：标题】

### 英文提示词（Gemini 首选 / Codex 兜底）
[英文提示词，16:9 科学图解——使用图解专属风格词，严禁混入 editorial photography]

### 中文说明
[内容描述、风格、配色建议；若该图采用 scripts/render_infographics.py 本地渲染，写明对应版式]
```

---

# 今日头条专属爆款三图封面提示词

## 【头条封面1：扎心痛点场景】
### 英文提示词
[16:9 写实摄影，直击现实生活痛点/情绪冲突]
### 中文说明
[痛点场景说明]

---

## 【头条封面2：关键食物反差对比】
### 英文提示词
[16:9 写实摄影，左右高反差食物或行为对比]
### 中文说明
[反差细节说明]

---

## 【头条封面3：科学证据与正向活力改变】
### 英文提示词
[16:9 写实摄影，阳光明媚/活力健康/科学突破]
### 中文说明
[正向赋能说明]
```

- 包含公众号封面、正文配图与今日头条专属三图封面的完整提示词。
- 每个配图和头条封面一个独立 section，用 `---` 分隔。


---

## 画面审美与平台分治规范（去图库摆拍感）

面向健康、运动与饮食科普，核心原则是**“真实有生命力 + 信息流 0.5 秒看懂”**，彻底告别全篇雷同的“灰米空房间远景摆拍”：

1. **三类核心视觉分工**：
   - **近景实拍底图 (Close-up Authentic Lifestyle)**：用于公众号封面、头条图 1/图 3 与小红书海报底图。**强制中近景或特写（主体占画面 60%~75%）**，按赛道切换真实环境（真实健身房器械光影、居家厨房餐桌、清晨户外步道），严禁所有文章千篇一律套用“空荡荡米色样板间 + 灰 T 恤远景小人”。
   - **强反差双图/叠加合成 (`scripts/compose_cover_visuals.py`)**：AI 只负责出高质量无字实拍底图，**头条三图（尤其图 1 痛点角标、图 2 左红右绿反差对比）与公众号轻杂志封面**优先用 `scripts/compose_cover_visuals.py` 叠加纯中文粗体大字、数据落差标签与红绿对比条（100% 零错字、零英文，手机缩略图一眼抓人）。
   - **典雅极简科学图解 (Minimalist Editorial Infographic)**：结构化对比/流程/分流图优先 `scripts/render_infographics.py` 本地直出 `1920×1080`；人体肌群/解剖示意由 Gemini 生成纯中文标注图（如 `配图1.png`）。

2. **提示词风格解耦（严禁摄影词与扁平图解词互相污染）**：
   - **摄影类（`cover.png`、`toutiao-cover-1~3.png` 及写实动作对照图）**使用近景真实摄影前缀：
     `authentic documentary lifestyle photography, medium close-up framing with subject filling 65 percent of frame, rich natural lighting and realistic textures, vivid and relatable everyday atmosphere, centered 1:1 safe zone with clean headroom`
   - **图解类（扁平科学示意 / 机制对比 `配图1~N.png`）**使用图解专属前缀（**严禁混入 `editorial photography` / `photorealistic` 等摄影词**）：
     `clean minimalist editorial scientific infographic, flat vector-style textbook illustration on warm off-white paper (#FAF7F2), crisp uniform line weight, calm and credible tone, Nature / Monocle diagram aesthetic`
   - 英文提示词正文中（除单引号内明确列出的简体中文标注词外）**严禁意外混入中文词汇**（如 `scientific运动 illustration`），`validate_workflow.py prompts` 会自动拦截。

3. **严格执行的负向约束（严禁词）与微信图审合规（见 `docs/wechat-compliance-guide.md`）**：
   - 每一张图的提示词中，必须显式约束：`NO sci-fi glow, NO neon lighting, NO glowing organs, NO exaggerated dramatic facial expressions, NO chaotic glowing particles, NO surreal horror elements`。
   - 严禁出现触发《微信公众平台运营规范》`4.2.4` / `4.26.1` / `3.3.4` 与《推荐运营规范》`5.3.1` / `5.3.5` 的视觉元素：露腰/露腹/裸肤量腰腿围/内衣泳装特写、写实手术/流血/真实脏器/皮肤溃烂照片、仿冒播放键/未读红点/二维码水印、未成年人低着装特写、人物切头切脚残缺构图；`validate_workflow.py prompts` 会依据 `config/wechat-compliance-rules.json` 自动拦截。

---

## 全域生图纯中文铁律（严禁出现任何英文）

所有生成的图片（包含公众号封面、正文配图、头条三图封面）面向中文读者，画面内所有出现的文字必须 100% 为规范简体中文，严禁出现任何英文单词或英文字母：

1. **全域覆盖**：
   - **公众号大封面 (`cover.png`)**：若有解剖结构、分子对比或主题字，必须全部为规范简体中文（如「脑干」「迷走神经」「小肠黏膜」「葡萄糖」）；
   - **正文插图与机理图 (`配图1~N.png`)**：流程节点、坐标轴、箭头指示、生化机制标签必须 100% 纯中文；
   - **今日头条三图封面 (`toutiao-cover-1~3.png`)**：人物场景中的道具包装（如饮料罐、食品袋、书刊）、海报标语、对比文字必须直接生成为纯中文（如「0糖气泡水」「肉桂卷」「0卡代糖水」「肠脑轴」），严禁出现英文品牌或英文标签（如 "Coke", "NO SUGAR", "CHEMICAL ZERO SUGAR SODA" 等一律严禁）。

2. **提示词编写强制规范**：
   - 只要画面可能包含文字或图示，英文提示词末尾必须显式追加纯中文约束句：
     `All text labels, diagram annotations, captions, and product packaging MUST be exclusively in Simplified Chinese characters, absolutely NO English words, NO English alphabet letters.`
   - 必须用单引号明确列出所有具体的中文词汇（如：`Clearly label in Simplified Chinese: '0糖气泡水', '肠脑轴', '迷走神经'`）；
   - 纯摄影无文字画面，明确指示 `clean visual without any English text`；
   - 严禁生成任何含英文标注的科普图、信息图或道具包装。

---

## 配图提示词安全规范

### 明确禁止的词汇类

- 人体器官/解剖学写实描述 → 改为抽象/隐喻表达。
- 医疗场景写实 → 改为 medical illustration / diagram / scientific visualization。
- 真实人物姓名/肖像 → 改为泛化描述（a scientist in lab coat）。
- 疾病症状写实 → 改为 cellular process / biological mechanism。
- 血液/创伤/暴力暗示。
- 药品/毒品/成瘾物质。
- 年龄暗示的孤立描述 → 改为 diverse age group。

### 具体改写规则

- 科学内容统一加 safety modifier：medical illustration / diagram / infographic。
- 解剖学概念使用 schematic / cross-section / abstract representation。
- 人体部位使用 silhouette / outline / icon 风格。
- 健康数据使用 chart / graph / data visualization。
- 提示词偏 educational / textbook-style / classroom diagram。
- 正文配图优先 isometric view / flat illustration。

---

## 生成后检查清单

| 检查项 | 要求 |
|--------|------|
| 封面比例 | 主封面按 `2.35:1` 设计，不再使用 `16:9` 作为公众号图文封面目标比例 |
| 封面构图 | 画面应优先服务 `2.35:1` 横向封面美感；关键文字不要贴边 |
| 封面中文渲染 | 含文字时末尾加 `all text labels in Simplified Chinese`；优先无文字构图 |
| 正文配图中文渲染 | 信息图/图表类加 `all chart labels, legends, and annotations in Simplified Chinese` |
| 配图编号 | 与 `article.md` 一致，从 `配图1` 连续编号 |
| 安全规范 | 无真实人物姓名、无解剖写实、无医疗场景写实 |

## 先写每张图回答的问题

每张图记录「读者看后能认出／区分什么」、对应字幕片段和可见对象。公众号封面突出整篇的核心对象，配图分别解释不同段落。微头条固定复用三张正文图，三图并排时也要讲清三个不同的信息。历史作品和同赛道作品只借构图方法，不能提供事实。
