# PDF 能力升级 TODO List

> 对标项目：[PageIndex](https://github.com/VectifyAI/PageIndex)
> 创建时间：2026-02-19
> 状态说明：`[ ]` 待完成 · `[x]` 已完成 · `[-]` 不做/跳过

---

## P0 — 高优先级（收益最大，建议首批实施）

### 1. [x] LLM 辅助 TOC 检测（正则失败时回退）

**背景**：当前 `detectPdfToc()`（`fileParser.ts:170-205`）仅用正则 `/^(\s{0,8})(.{2,60}?)[\s\.\-–·]{2,}(\d{1,4})\s*$/` 匹配，只能识别"标题......页码"格式。很多 PDF 目录使用制表符对齐、空格填充、无分隔符等格式，正则全部漏掉。PageIndex 使用 LLM 逐页检测 TOC，覆盖率远高于正则。

**目标**：正则检测失败时，自动回退到 LLM 检测，显著提升 TOC 识别率。

**实现方案**：

1. 在 `fileParser.ts` 中新增函数 `detectPdfTocWithLLM(pageTexts: string[]): Promise<TocEntry[] | null>`
2. 取前 8-10 页文本（比当前的 5 页更多，但不像 PageIndex 的 20 页那样激进）
3. 拼接为一次 LLM 调用，prompt 要求：
   - 判断哪些页包含目录内容
   - 从目录中提取结构化条目：`{ title, level, pageNum }`
   - 输出 JSON 数组格式
4. 参考 prompt 设计：
   ```
   以下是一份 PDF 文档前 N 页的文本。请判断其中是否包含目录（Table of Contents）。
   如果有目录，请提取所有目录条目，返回 JSON 数组：
   [{ "title": "章节标题", "level": 1, "pageNum": 5 }, ...]
   level: 1=一级标题, 2=二级标题, 3=三级标题
   pageNum: 目录中标注的页码数字（如果没有页码则填 -1）
   如果没有目录，返回空数组 []
   ```
5. 在 `parsePDF()` 中修改调用链：
   ```
   const toc = detectPdfToc(pageTexts);       // 先用正则
   if (!toc) {
     toc = await detectPdfTocWithLLM(pageTexts);  // 回退 LLM
   }
   ```

**涉及文件**：
- `utils/fileParser.ts` — 新增 `detectPdfTocWithLLM()`，修改 `parsePDF()` 调用链
- `services/geminiService.ts` — 可能需要复用/导出 LLM 调用工具函数

**验收标准**：
- 对于正则检测不到目录的 PDF（如目录用空格对齐、中文格式"第一章 概述 1"），LLM 能成功提取
- 正则成功时不触发 LLM 调用（节省 token）
- LLM 返回结果经过与现有 `TocEntry[]` 相同的校验（≥3 条目、页码非递减率 ≥60%）

---

### 2. [x] 页码偏移量计算（修复 TOC 页码与物理页码错位）

**背景**：当前 `buildStructuredPdfText()`（`fileParser.ts:211-231`）直接用 TOC 标注的页码作为 PDF 物理页索引（`pageNum === pageIndex + 1`）。但很多 PDF 正文从物理第 3-5 页开始（前面有封面、版权页、目录本身），TOC 标注的"第 1 页"实际对应 PDF 物理第 4 页。PageIndex 通过 `calculate_page_offset()` 自动计算偏移量。

**目标**：自动检测 TOC 页码与 PDF 物理页码的偏移，确保标题插入到正确位置。

**实现方案**：

1. 在 `fileParser.ts` 中新增函数 `calculatePageOffset(pageTexts: string[], toc: TocEntry[]): number`
2. 算法逻辑：
   - 取 TOC 前 3 个条目的 `title` 和 `pageNum`
   - 对每个条目，在 `pageTexts` 中搜索 title 首次出现的物理页索引
   - 计算 offset = 物理页索引 - tocPageNum（取中位数或众数）
   - 返回 offset 值（通常为 0-10 的正整数）
3. 在 `buildStructuredPdfText()` 中应用偏移：
   ```typescript
   const offset = calculatePageOffset(pageTexts, toc);
   // 原来: sorted[tocIdx].pageNum === pageNum
   // 改为: sorted[tocIdx].pageNum + offset === pageNum
   ```
4. 标题搜索策略：
   - 精确匹配：`pageTexts[j].includes(title)`
   - 模糊匹配：去除空格后比较、包含前 N 个字
   - 如果找不到任何匹配，offset = 0（保守回退）

**涉及文件**：
- `utils/fileParser.ts` — 新增 `calculatePageOffset()`，修改 `buildStructuredPdfText()`

**验收标准**：
- 对于封面+版权页+目录占 3 页的 PDF，TOC 中"第 1 页"的内容能正确映射到物理第 4 页
- offset 为 0 时行为与现有完全一致（向后兼容）
- 搜索标题时不会误匹配目录页本身的文本（应从 TOC 结束后的页面开始搜索）

---

## P1 — 中优先级（中等工作量，明显提升质量）

### 3. [x] TOC 条目验证与修复

**背景**：PageIndex 在提取 TOC 后会做 `check_title_appearance()` 验证每个条目是否在对应页真实出现，并用 `fix_incorrect_toc()` 修复错误映射。当前项目提取 TOC 后直接使用，不做验证。

**目标**：对 TOC 映射结果进行抽样验证，发现明显错误时尝试自动修复。

**实现方案**：

1. 新增函数 `validateTocMapping(pageTexts: string[], toc: TocEntry[], offset: number): TocEntry[]`
2. 验证逻辑：
   - 对每个 TOC 条目，检查 `pageTexts[entry.pageNum + offset - 1]` 是否包含 `entry.title`（或标题的前 6 个字符）
   - 如果不包含，尝试在 ±2 页范围内搜索
   - 如果找到，修正 `pageNum`
   - 如果完全找不到，保留原值（可能是 OCR 误差或格式差异）
3. 统计匹配率：如果 < 30% 的条目能验证通过，视为 TOC 提取错误，返回 null（触发无 TOC 回退路径）
4. 调用位置：在 `parsePDF()` 中，`detectPdfToc()` 或 LLM 检测成功后、`buildStructuredPdfText()` 之前

**涉及文件**：
- `utils/fileParser.ts` — 新增 `validateTocMapping()`，修改 `parsePDF()` 流程

**验收标准**：
- 页码偏移 1-2 页的错误能被自动修复
- 完全错误的 TOC 提取结果能被识别并丢弃（回退到无 TOC 路径）
- 验证过程不增加 LLM 调用（纯文本匹配）

---

### 4. [x] 扩大 TOC 扫描范围 + 多页 TOC 拼接

**背景**：当前仅扫描前 5 页（`fileParser.ts:171`），且每页独立检测。PageIndex 扫描前 20 页并支持多页 TOC 拼接。大型文档（如技术规范、法律合同）的目录经常超过 5 页。

**目标**：扩大扫描范围到 10-15 页，支持连续多页 TOC 的拼接。

**实现方案**：

1. 修改 `detectPdfToc()` 中的扫描范围：
   ```typescript
   // 从 5 页扩大到 Math.min(15, pageTexts.length)
   const scanPages = Math.min(15, pageTexts.length);
   const scanText = pageTexts.slice(0, scanPages).join('\n');
   ```
2. 新增多页连续性检测：
   - 逐页统计 TOC 行匹配数
   - 如果第 N 页有 ≥ 2 个 TOC 匹配行，第 N+1 页也有，视为多页 TOC
   - 如果第 N 页有 TOC 行但第 N+1 页没有，终止拼接
   - 这样可以只精确提取目录页的内容，避免把正文误判为目录
3. 对 LLM 回退路径同步调整：`detectPdfTocWithLLM()` 也扫描更多页

**涉及文件**：
- `utils/fileParser.ts` — 修改 `detectPdfToc()` 扫描范围和拼接逻辑

**验收标准**：
- 10 页目录的 PDF 能完整提取所有条目
- 正文中偶尔出现的类似目录格式的行不会被误判（通过连续性检测过滤）
- 短文档（< 10 页）不受影响

---

### 5. [x] 无 TOC 文档的分组式 LLM 结构提取

**背景**：当前 `generateDocumentStructure()`（`geminiService.ts:345-397`）只取前 6000 字符让 LLM 生成标题。PageIndex 的 `process_no_toc()` 将全文按 token 分组（每组 ≤ 20k tokens），逐组让 LLM 提取结构，并用 continuation prompt 保持上下文一致性。

**目标**：对长文档的完整内容进行分组式结构提取，而不是只看前 6000 字符。

**实现方案**：

1. 修改 `generateDocumentStructure()` 增加分组逻辑：
   ```typescript
   const MAX_CHARS_PER_GROUP = 12000; // ≈ 4000-6000 tokens for Chinese
   ```
2. 将文档按段落边界分组，每组不超过 MAX_CHARS_PER_GROUP
3. 第一组用初始 prompt（如当前）
4. 后续组用 continuation prompt：
   ```
   继续分析以下文本，这是文档的后续内容。请保持与之前生成的标题层级一致。
   当前最后一个标题是：{lastHeading}
   ```
5. 拼接所有组的结果

**涉及文件**：
- `services/geminiService.ts` — 重构 `generateDocumentStructure()`

**验收标准**：
- 20 页以上无目录 PDF 的全文都能获得结构化标题
- 前后组的标题层级一致，不会出现结构断层
- 小文档（< 6000 字符）行为不变

---

## P2 — 较低优先级（较大工作量，锦上添花）

### 6. [ ] 大节点 LLM 递归拆分

**背景**：当前大 chunk 只按字符数硬切（> 2000 字符按句子拆分）。PageIndex 的 `process_large_node_recursively()` 对超过 10 页或 20k tokens 的节点调用 LLM 生成子级标题，递归拆分为更有语义意义的子节点。

**目标**：对超大 tree chunk（内容丰富但无子级 heading），用 LLM 生成子标题后递归拆分，保留语义完整性。

**实现方案**：

1. 在 `textChunker.ts` 或 `geminiService.ts` 中新增：
   ```typescript
   async function splitLargeNodeWithLLM(
     content: string,
     heading: string,
     parentId: string
   ): Promise<TreeTextChunk[]>
   ```
2. 触发条件：chunk 内容 > 5000 字符，且 `childIds` 为空（叶子节点）
3. 用 LLM 为内容生成 2-4 个子标题
4. 按子标题位置拆分内容
5. 生成的子 chunk 设置正确的 parentId/childIds 树关系
6. 在 `analyzeFileContent()` 的 chunking 阶段调用

**涉及文件**：
- `utils/textChunker.ts` — 新增 `splitLargeNodeWithLLM()`
- `services/geminiService.ts` — 在 chunking 流程中调用

**验收标准**：
- 一个 8000 字符的叶子 chunk 能被拆分为 2-3 个语义完整的子 chunk
- 子 chunk 的 parentId 指向原始 chunk
- 小 chunk（< 5000 字符）不触发 LLM 调用

---

### 7. [ ] PDF 文本提取质量优化

**背景**：当前 `parsePDF()` 使用 `page.getTextContent().items.map(item => item.str).join(' ')`，所有文本元素用空格拼接。这会丢失段落结构、换行信息，导致提取的文本一团糊。PageIndex 使用 PyMuPDF 的 `page.get_text()` 获得格式更好的文本。

**目标**：优化 PDF 文本提取，保留段落结构和基本换行。

**实现方案**：

1. 利用 pdfjs 的 `textContent.items` 中的 `transform` 属性（包含坐标信息）
2. 检测行尾：如果相邻 item 的 y 坐标差异大于行高阈值，插入 `\n`
3. 检测段落：如果 y 坐标差异大于 1.5 倍行高，插入 `\n\n`
4. 参考实现：
   ```typescript
   let lastY = null;
   const lineHeight = estimateLineHeight(items); // 取 y 差值的中位数
   for (const item of items) {
     const y = item.transform[5]; // y 坐标
     if (lastY !== null) {
       const gap = Math.abs(lastY - y);
       if (gap > lineHeight * 1.5) text += '\n\n';
       else if (gap > lineHeight * 0.5) text += '\n';
     }
     text += item.str;
     lastY = y;
   }
   ```

**涉及文件**：
- `utils/fileParser.ts` — 重构 `parsePDF()` 中的文本拼接逻辑

**验收标准**：
- 提取的文本保留段落分隔（双换行）
- 同一段落内的文本不会被错误换行
- 表格区域的文本不会严重错位（可接受不完美）

---

### 8. [ ] 文档级描述生成

**背景**：PageIndex 通过 `generate_doc_description()` 为整个文档生成一段概括性描述，用于文档级检索。当前项目虽有 `summary` 字段，但只有 2 句话的摘要，缺少详细的文档概述。

**目标**：在文件元数据中增加更详细的文档描述（200-500 字），提升文档级检索的召回率。

**实现方案**：

1. 在 `analyzeFileContent()` 中，利用已有的 chunk summary 拼接生成文档概述
2. prompt：将所有 chunk heading + summary 列表交给 LLM，生成 200-500 字的文档综述
3. 存入 `FileMetaData` 新字段 `description`

**涉及文件**：
- `types.ts` — `FileMetaData` 增加 `description?: string` 字段
- `services/geminiService.ts` — `analyzeFileContent()` 中新增描述生成步骤

**验收标准**：
- 文档描述涵盖主要章节主题
- 不超过 500 字
- 向后兼容：缺少 description 字段的旧数据不受影响

---

## P3 — 探索性（可选方向）

### 9. [ ] PDF 页面图片检索补充（Vision RAG）

**背景**：PageIndex 的 cookbook 中有 Vision RAG 方案——直接用 PDF 页面渲染图片做检索，跳过文本提取。当前项目已有 Gemini Vision OCR 基础设施（`ocrPdfWithGemini()`），可以扩展为：对文本提取质量差的页面，保留页面图片作为补充检索源。

**目标**：对文本提取效果差的页面（图表密集、扫描质量差），保留渲染图片用于 RAG 检索时的视觉辅助。

**实现方案（概念设计）**：

1. 在 `parsePDF()` 阶段，识别"低质量文本页"（文本长度 < 50 字符但非空白页）
2. 将这些页渲染为图片，存储 base64
3. RAG 检索时，如果匹配到包含图片的 chunk，将图片与文本一起发给多模态 LLM 回答
4. 需要新增 `DocChunk.imageData?: string` 字段

**涉及文件**：
- `types.ts` — DocChunk 增加 `imageData` 字段
- `utils/fileParser.ts` — 识别低质量页并渲染图片
- `services/geminiService.ts` — RAG 检索时处理图片 chunk

**注意**：此功能会显著增加存储开销（每页图片 ≈ 100-500KB base64），需要评估 IndexedDB 存储容量限制。

---

### 10. [ ] PDF 表格智能提取

**背景**：PageIndex 和当前项目对 PDF 中的表格处理都很弱（纯文本提取会打乱表格结构）。对于表格密集型文档（财务报表、数据表），这是一个明显的短板。

**目标**：识别 PDF 中的表格区域，保留结构化的表格格式。

**实现方案（概念设计）**：

1. 利用 pdfjs 的坐标信息，启发式检测表格区域（网格状排列的文本元素）
2. 或者使用 Gemini Vision 对疑似表格页面做结构化提取
3. 提取的表格转为 Markdown table 格式，嵌入到文档文本中

**注意**：这是一个复杂度较高的功能，建议作为独立版本迭代。

---

## 附录：文件改动地图

| 文件路径 | 涉及的 TODO 项 | 改动类型 |
|---------|---------------|---------|
| `utils/fileParser.ts` | #1, #2, #3, #4, #7, #9 | 新增函数 + 修改现有逻辑 |
| `services/geminiService.ts` | #1, #5, #6, #8, #9 | 新增函数 + 修改 `analyzeFileContent()` |
| `utils/textChunker.ts` | #6 | 新增 `splitLargeNodeWithLLM()` |
| `types.ts` | #8, #9, #10 | 新增可选字段 |

## 附录：PageIndex 中不跟进的特性及原因

| 特性 | 不跟进原因 |
|-----|----------|
| PyPDF2 + PyMuPDF 双引擎 | 前端项目只能用 pdfjs-dist |
| 逐页 LLM 判断 TOC（20 次调用） | Token 消耗过大，合并为单次调用更合理 |
| 扫描 20 页找 TOC | 过于激进，10-15 页足够覆盖绝大多数文档 |
| 商业 OCR 模型 | 已有 Gemini Vision OCR 回退，够用 |
| asyncio 并发 | 前端 JS 单线程，无直接对等方案（可用 Promise.all） |
