# 保险条款问答 Demo

[打开在线演示](https://seanfan1228-a11y.github.io/insurance-rag-python/)

王一帆的 AI 应用开发作品。四个工作区以按钮切换，保留本次问题、检索参数、证据和评测结果。

核心实现为 [Python 检索与评测引擎](insurance_rag/engine.py)，可在命令行独立运行。网页的 Web Worker 运行由同一份源码导出的版本。

| 工作区 | 可以操作的内容 |
| --- | --- |
| 问答 | 点「多条件」，先看 Top 3 的证据缺口，再点「改用 Top 5 并运行」对照候选和核验引用。点击引用编号可定位到保单原文。 |
| 证据 | 逐条检查候选与检索分数，切换保单原文和 Grounding 校验。可模拟一条无出处的草稿，检查拦截和复核原因。 |
| 评测 | 在限定路由与全库检索设置下，运行同一套 15 道合成题比较 Top 3、5、8。逐题结果分页，可复跑。 |
| 技术对照 | 对照简历和面试问答模块三，查看文档解析、路由、检索、上下文、校验与复核。 |

## Dify 与 Notion 成果展示

### Dify 工作流

输入问题后，先按产品和场景收窄检索范围，再做 TF-IDF Top-K 排序和证据组装。证据齐全时生成带条款 ID 的摘录并校验引用，证据有缺口时输出追问或人工复核原因。截图按执行顺序分两行展示 Dify 中可试跑的工作流。

[![Dify 工作流，从产品与场景路由到引用校验和复核分支](evidence/dify-workflow.png)](evidence/dify-workflow.png)

### Notion 知识库

每行对应一个条款片段，按产品、场景和案例属性组织。「片段包含内容」列展示切分范围。比如 `A-01` 把住院给付、等待期和既往症免责保存在同一个片段里，检索到保障责任时也能一起核对适用条件。

[![Notion 条款片段库，展示产品分组、场景、案例属性和片段包含内容](evidence/notion-chunking.jpg)](evidence/notion-chunking.jpg)

两张图均使用合成保单。条款 ID 在 Notion、Dify 和在线 Demo 中对应一致。Dify 原生 Embedding 与 LLM 链路仍待配置模型和知识库。

## Python 实现

[`insurance_rag/engine.py`](insurance_rag/engine.py) 实现语义条款解析、多级元数据、意图路由、字符二元组 TF-IDF 检索、上下文组装、引用校验和评测。发布前用 `python -m insurance_rag.export_browser` 将引擎导出到 `docs/policy_engine.py`。浏览器加载固定版本的 Pyodide 后，在 Web Worker 中执行该导出文件。HTML/CSS 和 JavaScript 负责布局、切页和渲染。问题和评测均在浏览器内处理。

原项目使用 Dify、Embedding 模型和 LLM，100 道离线题经人工审核，端到端准确率约 92%。网页用合成保单、确定性摘录和 15 道独立评测题呈现这套工程思路。

## 本地运行

使用 Python 3.10 或更新版本。在仓库根目录执行：

```sh
python -m unittest discover -s tests -v
python -m insurance_rag "医疗 A 住院报销比例是多少？"
python -m insurance_rag --evaluate --top-k 5
python -m insurance_rag.export_browser --check
python -m http.server 8000 --directory docs
```

服务启动后访问 [本地网页](http://localhost:8000/)。GitHub Pages 发布源为 `main` 分支的 `/docs`。
