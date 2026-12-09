# 图片生成指南

本文件定义 Step 5 使用 `cover_prompt.md` 生成公众号封面、正文配图与今日头条专属三图封面的执行规则。只有实际调用图片生成工具时才需要读取本文件。

---

## 生图优先级与路由规则（强制）

按 **“首选 Gemini，GPT 兜底”** 的原则选择生图路径：

1. **第一优先级（首选：Gemini 路径）**：
   - 当前会话明确暴露且可调用环境原生生图工具（如 `generate_image`）或 Gemini Imagen 接口时，**必须优先使用 Gemini 逐张生成**。
   - 仅列出 `imagegen` skill 不足以证明原生工具可用；必须同时确认当前会话实际暴露了可调用的原生生图工具。
2. **第二优先级（兜底：GPT 路径）**：
   - 仅当 Gemini 路径出现工具未暴露、不可调用、报错、配额耗尽、网络异常或单张生成失败时，才自动切换使用 **GPT**（OpenAI / GPT-Image-2 / `baoyu-image-gen --provider openai` 或 `codex-cli`）进行兜底补全。
3. **不可用**：
   - 若 Gemini 与 GPT 均无法生成时，停止并向用户报告，由用户决定后续处理。

无论使用哪种后端，生成的图片必须严格符合尺寸与比例规范，并通过 `validate_workflow.py images` 客观门禁。

---

## 前提条件

- 两条路径共同要求 `python3 scripts/validate_workflow.py skills skills.lock.json` 返回 `OK`，`cover_prompt.md` 已通过提示词校验，输出目录可写，并且同名旧图已按备份规则处理。
- Gemini 路径优先检测当前会话中原生生图工具是否可调用，或 Gemini 接口可用性。
- GPT 兜底路径在 Gemini 失败或不可用时触发，使用 OpenAI / GPT-Image-2 / codex-cli 渠道。

---

## 核心生成策略

- 调用任何外部 Skill 或图片工具前，先运行公共兼容性检查 `python3 scripts/validate_workflow.py skills skills.lock.json`。
- **全域生图纯中文铁律**：所有生成图片（公众号封面、全部正文配图、头条专属三图）画面内出现的文字、解剖标签、机制箭头、产品包装（如无糖饮料罐）必须 100% 在生图时直接渲染为规范简体中文，严禁出现任何英文单词或英文字母。若图片出现英文残留，属于不合格产物，必须针对该图片重生成纠正。
- **逐张生成**：每次调用只传当前图片的 prompt 和目标比例，按公众号封面、正文配图（1~N）、头条三图封面（1~3）的顺序依次生成。
- **失败重试策略**：若某张图片在 Gemini 路径生成失败，针对该图片切换到 GPT 兜底生成，已成功的图片无需重复生成。
- 先检查 PNG、编号和比例，再以信息流缩略尺寸查看一次。对照视觉任务检查主体、关系、中文、裁切与三图差异，发现具体错误时仅返工对应图片。


---

## 资产与文件契约

读取 `articles/<YYYYMMDD-HHMMSS>/cover_prompt.md` 中的英文提示词，严格输出以下文件：

| 资产名称 | 文件路径 | 目标比例 | 说明 |
| :--- | :--- | :--- | :--- |
| **公众号主封面** | `articles/<YYYYMMDD-HHMMSS>/cover.png` | `2.35:1` | 公众号大图封面 |
| **正文插图** | `articles/<YYYYMMDD-HHMMSS>/配图1.png` ~ `配图N.png` | `16:9` | 对应文章内各配图点位 |
| **头条封面 1** | `articles/<YYYYMMDD-HHMMSS>/toutiao-cover-1.png` | `16:9` | 拟用标题的核心对象 |
| **头条封面 2** | `articles/<YYYYMMDD-HHMMSS>/toutiao-cover-2.png` | `16:9` | 正文支持的对照或细节 |
| **头条封面 3** | `articles/<YYYYMMDD-HHMMSS>/toutiao-cover-3.png` | `16:9` | 另一动作、对象或应用 |

---

## 覆盖与备份规则

如果文章目录里已存在同名图片，先备份旧图再保存新文件（文件名追加 `.backup-YYYYMMDD-HHMMSS`）。

备份必须保留到 Step 7 用户确认当前文章、HTML 和图片后。确认前不得因为新图片已经存在而删除备份；确认后才能删除。若确认后再次修改任何资产，原确认自动失效。

---

## 完整执行流程

### 0. 兼容性检查

```bash
python3 scripts/validate_workflow.py skills skills.lock.json
```

### 1. 提取提示词

读取 `articles/<YYYYMMDD-HHMMSS>/cover_prompt.md`，提取公众号封面、正文配图和头条三图封面的完整英文 Prompt。

### 2. 执行生图（Gemini 优先 ➔ GPT 兜底）

#### 步骤 2A：结构化图解优先本地直出 + 摄影/动作图优先 Gemini
- **纯文字结构化图解**（分流三卡、对比表、步骤流、节律波形）：优先运行 `python3 scripts/render_infographics.py <infographics.json> --out-dir articles/<YYYYMMDD-HHMMSS>`，3 秒直出 1920×1080 纯中文 PNG（零错字、零英文残留）。
- **写实摄影与复杂人体动作/解剖图**：调用可调用的原生 `generate_image` 工具或 Gemini 生图通道，逐张传入 prompt 与 `AspectRatio`（如 `16:9`），保存至文章目录对应文件名。

#### 步骤 2B：若 Gemini 失败，使用 `image_pipeline.py` 一键 GPT 兜底断点补跑
- 自动切换到 GPT 渠道（`codex-cli` / `baoyu-image-gen`，并发已配置为 `2`），仅补跑缺失或比例未通过的图片：
```bash
python3 scripts/image_pipeline.py run-fallback articles/<YYYYMMDD-HHMMSS> --jobs 2
```

### 3. 自动后处理与客观校验

生成完成后，先对 `cover.png` 执行防切头 `2.35:1` 智能裁切与尺寸规范化（可选），再运行双门禁校验：

```bash
python3 scripts/image_pipeline.py postprocess articles/<YYYYMMDD-HHMMSS> --cover-focus upper --normalize-size
python3 scripts/validate_workflow.py images articles/<YYYYMMDD-HHMMSS>
python3 scripts/validate_workflow.py image-ocr articles/<YYYYMMDD-HHMMSS>
python3 scripts/workflow_state.py pass articles/<YYYYMMDD-HHMMSS> step_5
```

校验器会严格核对 `cover.png`（2.35:1）、全部 `配图N.png`（16:9）与 `toutiao-cover-1~3.png`（16:9）是否存在、比例是否精准、格式是否有效；`image-ocr` 使用 macOS 原生 Vision OCR 自动扫描全部生成图，拦截任何英文单词残留。也可以用 `python3 scripts/image_pipeline.py verify articles/<YYYYMMDD-HHMMSS>` 一次性查看全套图片像素尺寸、体积与双校验结果。

### 4. 清理临时文件

图片客观检查通过后，删除临时文件（如 `batch.json`、临时生成的缓存等），进入 Step 6 生成公众号 HTML。
