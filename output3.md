[Page 1 OCR]
驾驭AI,重塑 Flutter 开发
一套将AI不确定性转化为高质量交付的生产力系统
Powered by Antigravity Al Team
NotebookLM

[Page 2 OCR]
AI 编程的强大,与它无法忽视的“不确定性”
!
AI 带来了前所未有的编码速度,但也伴随着难以预测的挑战。它的输出时常偏离架构、引入细微错误、
或在大型任务面前逻辑混乱。开发者花费大量时间在“纠正”而非“创造”,这阻碍了真正的生产力。
NotebookLM

[Page 3 OCR]
我们提供的不是代码,而是一套嵌入架构师智慧的生产力系统

本模版的核心价值是消除AI的“不确定性”。
它通过两大支柱,将资深架构师的经验和规则固化,
迫使 AI 在严格的约束下工作。

`.rules`(铁律文件)
定义了项目的核心架构、代码风格和禁止行为。这
是AI 不可逾越的边界,是保证代码质量的基石。
`.agent/workflows`(标准作业程序)
固化了从原型生成到代码开发的标准流程,确保
每一步协作都有据可依,高效且可重复。

[Page 4 OCR]
第一步:组建你的AI乐队与指挥台
指挥台(AI编程工具)
乐队成员(模型能力与分工)
模版支持主流 AI IDE,关键是确保`.rules`生效。
Kiro:默认自动读取根目录`.rules`。
Cursor:全局设置或在项目根目录创建
`.cursorrules`文件。
Gemini 3.0 (Latest)
角色:视觉与性能大师
优势:极强的多模态解析(视频/截图)、UI视
觉像素级还原、性能优化。
场景:根据设计稿截图生成原型、复杂3D渲染。
Windsurf:在项目根目录创建
`.windsurffrules`文件。
自定义工具?
你的首轮对话必须包含:“请先读取项目根目录的.rules
文件,它是你后续所有行为的终极铁律。”
Claude 4.5
角色:逻辑与架构宗师
优势:逻辑推导的顶峰、语义理解精准、代码
生成错误率极低。
场景:核心业务架构设计、高难度 Bug 诊断。
NotebookLM

[Page 5 OCR]
工作流第一站:在AI Studio 生成像素级原型
要实现像素级还原的应用,我们不直接编写 Flutter。第一步是在 Google Al Studio 上,
通过与AI 对话,生成一个完美的、可运行的 React + TailwindCSS 原型。
I_
DEMOS
!
Google Al Studio
React + TailwindCSS
原型代码
设计稿/手绘稿
“这个原型,将成为AI 后续所有 Flutter 代码转换的‘唯一真理来源”。”
NotebookLM

[Page 6 OCR]
精准提示词: 扮演“角色”,引导AI产出专家级原型
通过为 AI 设定一个专家角色,你可以显著提升原型代码的质量和保真度。
强烈推荐
Scenario A: 从零开始构思页面
角色扮演:“你现在是一名资深UI设计师和产品专家...”
提示词示例:“...请为我设计一个[XX 业务]的App 页
面。使用 React + TailwindCSS + Lucide Icons。
要求:背景采用柔和科技感,间距遵循 8px 网格。”
Scenario B:根据参考图/手绘稿生成
操作:上传心仪的 App 截图或手绘线框图。
角色扮演:“你是一名像素级还原专家...”
提示词示例:“...请分析这张截图的布局、色彩、图标及
交互逻辑,并将其转化为一个完整的、可运行的 React +
Tailwind 组件代码。请确保间距和字体比例与截图保持
高度一致。”
NotebookLM

[Page 7 OCR]
同步真理:将原型代码注入项目,建立开发基准
1. 存放
将 AI Studio 生成的所有原型代码文件,放入项目根
目录下的`prototypes/`文件夹。
2. 配置(首次运行)
确保已安装`git`。
编辑`scripts/config.sh`,将
`PROTOTYPE_REPO_URL`修改为你的原型仓库地址。
执行`chmod +x scripts/*.sh`赋予脚本权限。
3. 同步
在项目根目录执行`./scripts/sync_prototypes.sh`。
prototypes/
蓝图
此脚本执行后,AI在后续开发中会将
`prototypes/`目录下的内容视为不可违背的
视觉和结构蓝图。
NotebookLM

[Page 8 OCR]
驾驭大型任务:拆解比编写更重要

“在AI Coding 中,‘拆解’是比
比‘编写’更重要的能力。”
The Wrong Approach
一个模糊的指令:“帮我开发一个完整的商城模块”
结果:逻辑混乱,代码不可控
The Right Approach (The Conductor's Method)
Step 1 启动指令:“我需要开发一个商城模块,请先不要写代
码。请你以技术负责人的身份,帮我列出这个模块的
任务清单,并按照依赖关系进行排序。”
Step 2 确认分解:人工审查AI拆分出的子任务(如:数据模型
定义 -> 接口 Mock -> 列表 UI...)
Step 3 分步执行:每次只让AI完成一个清晰的子任务。
NotebookLM

[Page 9 OCR]
开发心法:小步快跑;稳健迭代

1. 绝不盲信(Never
Trust Blindly)
AI 的每一次“完成”都只是它
眼中的完成。每个子任务完成
后,必须先进行人工验证或预
览运行,再进行下一步。
2. 微步迭代(Iterate
in Micro-steps)
宁愿分10次小提交,也不要
让AI一次修改20个文件。这
让回溯和调试变得极其简单。
3. 人工复核
(Review Manually)
关键业务逻辑,如支付、权
限、核心算法,务必逐行进行
人工 Code Review。AI 是副
驾,你永远是机长。

NotebookLM

[Page 10 OCR]
协作的艺术:用“角色扮演”解锁AI的专家潜能

单向的指令只能得到平庸的代码。通过赋予AI不同的专家角色,你可以引导它从
更高维度思考问题,产出包含深刻见解的方案。

产品经理模式
“请站在产品经理的角度,分析这个登录流程
是否会因为步骤繁琐而导致用户流失,并给出
具体的优化建议。”
前端架构师模式
“请以前端架构师的身份,检查我的
`BaicBaseViewModel`是否存在过度耦合的问
题,并用更优雅、更易于测试的方式进行重
构。”
NotebookLM

[Page 11 OCR]
常用指令速查手册(MVP)
任务
指令
说明
将原型转化为
Flutter 代码
`/prototype-to-code [文件名]`
AI 将读取指定的原型文件,并依
据`.rules`将其转换为 Flutter
代码。
分析并修复编译
错误
`/analyze-error[粘贴完整的错
误日志]`
AI 会分析错误堆栈,并结合上下
文给出修复建议。
开启一个新功能或
模块前
“我们即将开始开发[XX]功能。请先重新读取`.rules`和
`PROJECT_SPECIFICATIONS.md`文件,确保你完全理解我们的视觉规范
和架构铁律。理解铗。
理解后请回复“确认”。”
NotebookLM

[Page 12 OCR]
模版的灵魂:超越 Flutter 的可迁移管理哲学

本模版的精髓并非代码,而是一套管理哲学:
先同步(原型)、后记录(规范)、再修复(迭代)。

这套哲学可以平滑迁移到任何技术栈。你只需要教会 AI 如何转换。
66“我有一套非常成熟的 Flutter 项目开发规范模版(主要包含铁律、原型
同步脚本、AI 工作流)。现在我需要开发一个 Native iOS (Swift +
SwiftUI)项目,请你保留这套管理逻辑,将其中的 Dart 代码、MVV
M 约束和目录结构,平滑转换为 Swift 版本对应的工程模版。”
وو
NotebookLM

[Page 13 OCR]
通往大师之路:给AI Coding 新手的三个忠告

1. 不要轻易妥协
如果 AI 给出的UI与原型有1像素的偏差,请明确指出,并引用
app_dimensions.dart里的规范,强制它修正。对细节的苛求会训练出更精准的 AI。

2. 疑问即停顿
养成习惯,凡是AI 说“我不确定”或其逻辑让你感到模糊时,不要点头。追问、澄清、
让它举例,直到你完全理解。

3. 维护`exception_history.md`
把每次遇到的棘手错误和解决方案记录下来。这是你训练 AI 和送给未来自己的最好
礼物。记录一次错误,胜过修复十次 Bug。

NotebookLM

[Page 14 OCR]
你不是在用工具,而是在指挥一支乐队
这个模版系统为你提供了乐谱(`.rules`)和指挥流程(`.workflows`)。
现在,轮到你来指挥 Gemini 和 Claude 这些顶级的乐手,将你的构想,演奏成一段华丽的乐章。
CR
C
2
开始你的创作吧。
Powered by Antigra NotebookLM