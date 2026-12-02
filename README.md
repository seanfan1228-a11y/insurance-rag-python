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

从保单准备到问答输出的流程如下。原生版的模型与知识库绑定仍待配置。

```mermaid
flowchart TD
    DOC["保单解析并保留条款层级"] --> CHUNK["按条款边界切分，标注产品、场景和案例属性"]
    CHUNK --> KB["索引与知识库"]
    QUERY["用户提问"] --> PRODUCT{"是否识别出唯一产品？"}
    PRODUCT -->|产品缺失或不明确| ASK["追问产品"]
    PRODUCT -->|已确认| SCENE["识别业务场景，按产品和场景收窄"]
    SCENE -->|场景明确| SEARCH["范围内检索 Top-K 相关片段"]
    SCENE -->|场景不明或置信度不足| REVIEW["输出人工复核提示与原因"]
    KB --> SEARCH
    SEARCH --> EVIDENCE["按条款 ID 和原文组装证据"]
    EVIDENCE --> READY{"证据是否齐全？"}
    READY -->|证据齐全| DRAFT["生成草稿，核对引用及适用条件"]
    READY -->|证据不足| REVIEW
    DRAFT -->|校验通过| ANSWER["输出答案和条款引用"]
    DRAFT -->|引用或条件未通过校验| REVIEW
```

| 版本 | 已实现与待配置的环节 |
| --- | --- |
| [Dify 可运行版](https://cloud.dify.ai/app/fc0ff981-fcaa-4c5e-8a9b-05888b90ca89/workflow) | 使用预切分的合成条款、规则路由、TF-IDF 检索和确定性摘录。已试跑带引用回答、产品追问和证据不足分支。 |
| [Dify 原生工作流草稿](https://cloud.dify.ai/app/8daef345-fb39-4a52-93fd-47aade47f1d4/workflow) | 画布包含轻量模型场景分类、知识库 Top 3 检索和基于证据的 LLM 生成。模型及知识库尚未绑定，发布校验还提示分支输出字段重名。 |

[查看 Dify 可运行版的完整画布原图](evidence/dify-workflow.png)

### Notion 知识库

每行对应一个条款片段，按产品、场景和案例属性组织。「片段包含内容」列展示切分范围。比如 `A-01` 把住院给付、等待期和既往症免责保存在同一个片段里，检索到保障责任时也能一起核对适用条件。

[![根据 Notion 实际记录排版的青禾医疗 A 条款样例，包含场景、案例属性和片段范围](evidence/notion-chunking.png)](evidence/notion-chunking.png)

图中选取了 Notion 条款库的实际样例记录。条款 ID 在 Notion、Dify 和在线 Demo 中对应一致。[Notion 知识库首页](https://app.notion.com/p/42a86db8cac08000a50cdbe78b10f120) · [条款片段库](https://app.notion.com/p/42a86db8cac081b0ad97c3d6ffda693a?v=42a86db8cac081709f2c000cda81dae9)

Dify 和 Notion 原页面按各自的工作区权限访问。流程图和合成条款展示可在本页直接查看。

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
