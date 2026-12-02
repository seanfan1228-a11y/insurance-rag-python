# Generated from insurance_rag/engine.py by python -m insurance_rag.export_browser.
"""Synthetic insurance-policy retrieval, citation checks and evaluation."""

import argparse
from collections import Counter
import json
import math
import re
import unicodedata


PRODUCTS = {
    "A": {"name": "青禾医疗 A", "aliases": ("青禾医疗a", "医疗a", "a款"), "waiting": 30,
          "deductible": "1,000 元", "rate": "80%", "limit": "1 万元"},
    "B": {"name": "青禾医疗 B", "aliases": ("青禾医疗b", "医疗b", "b款"), "waiting": 60,
          "deductible": "2,000 元", "rate": "70%", "limit": "2 万元"},
    "C": {"name": "青禾意外 C", "aliases": ("青禾意外c", "意外c", "c款"), "waiting": 0,
          "deductible": "200 元", "rate": "90%", "limit": "5,000 元"},
}
SCENES = {
    "coverage": ("保障责任", ("住院", "入院", "保障范围", "保障责任", "能报多少", "保什么", "报销比例", "免赔额", "自付", "治疗费用")),
    "waiting": ("等待期", ("等待期", "生效后", "买了", "观察期", "投保后", "多久才", "生效多久")),
    "exclusion": ("既往症与免责", ("既往症", "既往病", "免责", "投保前", "原有疾病", "除外")),
    "claim": ("理赔材料", ("理赔材料", "报销材料", "理赔流程", "申请理赔", "索赔", "提交", "票据", "准备什么",
                       "报销要带", "发票", "需要材料", "交哪些材料")),
    "hospital": ("适用医院", ("医院范围", "医院等级", "私立医院", "指定医院", "公立医院", "医院条件")),
}
TOP_KS = (3, 5, 8)
BARE_CODE = re.compile(r"(?<![a-z0-9])[abc](?![a-z0-9])")
UNCOVERED = re.compile(r"保费|续保|退保|退费|境外|海外|牙科|牙齿|针灸|门诊|生育|疫苗|药品目录|外购药|癌症")
EXPLICIT_COVERAGE = re.compile(r"保障范围|住院.*赔|保什么|免赔额|报销比例|能报多少|保障责任|入院.*报销")
SYNONYMS = (
    (re.compile(r"观察期|买了多久才|投保后多久"), "等待期"),
    (re.compile(r"入院"), "住院"),
    (re.compile(r"报销要带|准备什么|交哪些材料|需要材料|报销材料"), "理赔材料"),
    (re.compile(r"投保前的病|既往病|原有疾病"), "既往症"),
    (re.compile(r"报销比例|能报多少"), "给付比例"),
)


def make_document(code, product):
    """Construct a synthetic source with natural section boundaries."""
    accident = code == "C"
    event = "意外伤害住院" if accident else "疾病住院"
    days = product["waiting"]
    waiting = (
        "意外伤害责任无等待期，自保单生效日起适用。疾病住院不在保障范围内。"
        if accident else
        f"疾病住院等待期为 {days} 天。保单生效后第 1 至 {days} 天内因疾病首次住院的费用不在保障范围内。"
    )
    exclusion = (
        "投保前已确诊疾病直接导致的治疗费用不属于意外伤害责任。"
        if accident else "投保前已确诊疾病及其并发症所致住院费用不予给付。"
    )
    coverage = (
        f"保障责任：在约定医院因{event}产生的合规费用，扣除 {product['deductible']} 后"
        f"按 {product['rate']} 计算，累计给付上限为 {product['limit']}。\n"
        f"适用限制：{waiting}\n免责条件：{exclusion}"
    )
    claim = (
        "申请意外住院理赔需提交医疗费用票据、住院记录及意外经过说明。"
        if accident else "申请住院理赔需提交住院病历、医疗费用票据、费用明细和出院小结。"
    )
    hospital = (
        "合规医院限二级及以上公立医院普通部。国际部、特需部与私立医院不适用。"
        if code == "B" else "合规医院限二级及以上公立医院普通部。未经列明的私立医院不适用。"
    )
    sections = [
        ("coverage", "住院医疗费用责任与限制", event, "主条款", coverage),
        ("waiting", "等待期及适用边界", "生效时间", "主条款",
         waiting if accident else waiting + "判断是否处在等待期，以医院入院登记日作为核验日期。"),
        ("exclusion", "既往症免责", "投保前已确诊", "主条款", exclusion),
        ("claim", "理赔材料", "住院申请", "主条款", claim),
        ("hospital", "约定医院范围", "医疗机构", "主条款", hospital),
        ("coverage", "费用结算说明", "费用汇总", "补充说明",
         "相同费用项目按费用明细核对。若已有其他渠道补偿，应先核对实际自付金额。"),
        ("claim", "材料补充说明", "资料缺项", "补充说明",
         "票据信息缺失时，可提供清晰的补充材料供审核。补件结果以复核为准。"),
        ("coverage", "重复费用和费用上限", "同笔费用", "补充说明",
         "同笔费用不能重复计入。累计给付上限以本产品保障责任主条款为准。"),
    ]
    raw = "\n\n".join(
        f"## {code}-{number:02d} | {scene} | {title} | {attribute} | {kind}\n{body}"
        for number, (scene, title, attribute, kind, body) in enumerate(sections, start=1)
    )
    return {"product": code, "title": product["name"] + "样例保单", "raw": raw}


def parse_document(document):
    """Preserve clause text and product, scene and case metadata."""
    for section in re.split(r"^## ", document["raw"], flags=re.M):
        if not section:
            continue
        header, body = section.strip().split("\n", 1)
        clause_id, scene, title, attribute, kind = header.split(" | ")
        yield {
            "id": clause_id, "product": document["product"], "source": document["title"],
            "scene": scene, "title": title, "attribute": attribute, "body": body,
            "primary": kind == "主条款",
        }


DOCUMENTS = [make_document(code, product) for code, product in PRODUCTS.items()]
CHUNKS = [chunk for document in DOCUMENTS for chunk in parse_document(document)]


def normalize(text):
    normalized = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", "", normalized)


def bigrams(text):
    canonical = normalize(text)
    for pattern, replacement in SYNONYMS:
        canonical = pattern.sub(replacement, canonical)
    return [
        word[index:index + 2]
        for word in re.findall(r"[^\W_]+", canonical)
        for index in range(len(word) - 1)
    ]


CHUNK_TOKENS = [bigrams("。".join(chunk[field] for field in ("title", "attribute", "body"))) for chunk in CHUNKS]
DOCUMENT_FREQ = Counter(token for tokens in CHUNK_TOKENS for token in set(tokens))


def vectorize(tokens):
    weighted = {
        token: tf * (1 + math.log((1 + len(CHUNKS)) / (1 + DOCUMENT_FREQ[token])))
        for token, tf in Counter(tokens).items()
    }
    norm = math.sqrt(sum(value ** 2 for value in weighted.values()))
    if norm == 0:
        return {}
    return {token: value / norm for token, value in weighted.items()}


VECTORS = {
    chunk["id"]: vectorize(tokens)
    for chunk, tokens in zip(CHUNKS, CHUNK_TOKENS)
}


def route_query(query):
    products = {code.upper() for code in BARE_CODE.findall(query)}
    products.update(
        code for code, product in PRODUCTS.items()
        if any(term in query for term in product["aliases"])
    )
    requested = [name for name, (_, terms) in SCENES.items() if any(term in query for term in terms)]
    # 住院可作为理赔材料或等待期问题的背景，需要额外信号才判为独立保障问题。
    if len(requested) > 1 and "coverage" in requested and not EXPLICIT_COVERAGE.search(query):
        requested.remove("coverage")
    return sorted(products), requested


def rank_chunks(query, candidates, requested):
    query_vector = vectorize(bigrams(query))
    ranked = []
    for chunk in candidates:
        similarity = sum(weight * query_vector.get(token, 0) for token, weight in VECTORS[chunk["id"]].items())
        matched = [term for term in SCENES[chunk["scene"]][1] if term in query]
        score = similarity + 0.3 * chunk["primary"] + 0.28 * (chunk["scene"] in requested)
        ranked.append({**chunk, "similarity": similarity, "score": score, "matched": matched})
    return sorted(ranked, key=lambda chunk: (-chunk["score"], chunk["id"]))


def build_context(question, product, requested, candidates):
    return {
        "instructions": [
            "只使用已确认产品的召回条款。每项结论标注条款 ID。",
            "回答保障问题时保留片段里的等待期及免责条件。",
            "主条款不齐、引用不实或场景不明时，转人工复核。",
        ],
        "question": question.strip(),
        "product": PRODUCTS[product]["name"],
        "scenes": [SCENES[scene][0] for scene in requested],
        "passages": [
            {
                "id": chunk["id"], "product": PRODUCTS[chunk["product"]]["name"],
                "scene": SCENES[chunk["scene"]][0],
                **{field: chunk[field] for field in ("source", "attribute", "body")},
            }
            for chunk in candidates
        ],
    }


def verify_draft(draft, required_ids, context):
    passages = {row["id"]: row for row in context["passages"]}
    if len(draft) != len(required_ids) or {row["id"] for row in draft} != required_ids:
        return False
    return all(
        row["id"] in passages
        and passages[row["id"]]["product"] == context["product"]
        and row["text"] == passages[row["id"]]["body"]
        for row in draft
    )


def ask(question, *, top_k=3, route=True, simulate_unsupported_draft=False):
    """Run a single question through routing, evidence selection and output checks."""
    top_k = top_k if top_k in TOP_KS else 3
    query = normalize(question)
    products, requested = route_query(query)
    checks = {"routing": "产品未唯一确认", "retrieval": "未运行", "evidence": "未运行", "grounding": "未生成草稿"}
    result = {
        "product": None, "requested": requested, "candidates": [], "citations": [],
        "poolSize": 0, "topK": top_k, "route": route, "checks": checks,
    }

    if len(products) != 1:
        reason = (
            "问题里出现了多款产品。请先指定 A、B 或 C 中的一款。"
            if products else "请在提问中补充青禾医疗 A、青禾医疗 B 或青禾意外 C。"
        )
        return {**result, "state": "clarify", "diagnosis": "产品不明确", "failureKind": "依据不足", "reason": reason}

    product = products[0]
    scope = [chunk for chunk in CHUNKS if chunk["product"] == product and chunk["scene"] in requested] if route else CHUNKS
    retrieved = rank_chunks(query, scope, requested)[:top_k] if requested else []
    comparable = [chunk for chunk in retrieved if chunk["product"] == product and chunk["scene"] in requested]
    main_by_scene = {chunk["scene"]: chunk for chunk in comparable if chunk["primary"]}
    missing = [SCENES[scene][0] for scene in requested if scene not in main_by_scene]
    context = build_context(question, product, requested, retrieved)
    checks.update(
        routing="产品与场景已确认" if requested else "产品已确认，场景未识别",
        retrieval=f"同产品最高余弦 {max(chunk['similarity'] for chunk in comparable):.3f}" if comparable else "未召回同产品条款",
        evidence="未核验",
    )
    result.update(product=product, candidates=retrieved, poolSize=len(scope), context=context)

    if UNCOVERED.search(query) or not requested:
        checks["evidence"] = "样例知识库不覆盖完整问题"
        return {
            **result, "state": "review", "diagnosis": "知识覆盖不足", "failureKind": "数据缺失",
            "reason": "样例条款没有覆盖当前问题的全部事项。建议人工核查实际保单和补充条款。",
        }
    if missing:
        checks["evidence"] = "缺少 " + "、".join(missing)
        return {
            **result, "state": "review", "diagnosis": "Top-K 证据不全", "failureKind": "召回截断",
            "reason": "还缺少关于" + "、".join(missing) + "的主条款。当前证据无法支持完整回答。",
        }

    citations = [main_by_scene[scene] for scene in requested]
    if any(chunk["similarity"] == 0 for chunk in citations):
        checks["evidence"] = "场景匹配，但至少一条主条款的余弦为零"
        return {
            **result, "state": "review", "diagnosis": "相关证据不足", "failureKind": "依据不足",
            "reason": "找到了同场景条款，但至少一项与问题没有文本向量重合，需要人工复核。",
        }

    checks["evidence"] = "全部必要主条款已召回"
    draft = [{"id": chunk["id"], "text": chunk["body"]} for chunk in citations]
    if simulate_unsupported_draft:
        draft[0]["text"] += "\n所有费用均可全额给付。"
    result["draft"] = draft
    if not verify_draft(draft, {chunk["id"] for chunk in citations}, context):
        checks["grounding"] = "拦截：草稿原文与来源不一致"
        return {
            **result, "state": "review", "diagnosis": "草稿校验失败", "failureKind": "生成幻觉（模拟）",
            "reason": "已拦截证据中不存在的草稿内容。请查看校验详情并人工复核。",
        }

    checks["grounding"] = "通过：引用 ID、产品和原文逐项一致"
    return {
        **result, "state": "answer", "citations": citations, "diagnosis": "证据齐全",
        "reason": f"以下摘录来自「{PRODUCTS[product]['name']}」样例保单。每个已识别场景均有主条款支持。",
    }


BENCHMARK = [
    ("事实查询", "青禾医疗 A 疾病住院的报销比例是多少？", "answer", ("A-01",)),
    ("事实查询", "医疗 B 的等待期有多长？", "answer", ("B-02",)),
    ("事实查询", "意外 C 住院的免赔额是多少？", "answer", ("C-01",)),
    ("同义改写", "B 款报销要带什么？", "answer", ("B-04",)),
    ("同义改写", "A 款买了多久才算过观察期？", "answer", ("A-02",)),
    ("同义改写", "医疗 B 入院治疗费用里多少需要自付？", "answer", ("B-01",)),
    ("多条件", "青禾医疗 B 的住院报销比例是多少？等待期内如何认定入院日期？既往症怎么免责，需要什么理赔材料？",
     "answer", ("B-01", "B-02", "B-03", "B-04")),
    ("多条件", "青禾医疗 A 的住院报销比例和理赔材料是什么？", "answer", ("A-01", "A-04")),
    ("多条件", "意外 C 的保障范围、指定医院和理赔材料是什么？", "answer", ("C-01", "C-04", "C-05")),
    ("边界与免责", "医疗 A 对投保前确诊的既往症有什么限制？", "answer", ("A-03",)),
    ("边界与免责", "青禾医疗 B 的私立医院适用吗？", "answer", ("B-05",)),
    ("边界与免责", "意外 C 投保后有等待期吗？", "answer", ("C-02",)),
    ("信息不足", "青禾医疗 A 的续保保费是多少？", "review", ()),
    ("信息不足", "住院的报销比例是多少？", "clarify", ()),
    ("信息不足", "青禾医疗 B 境外住院如何报销？", "review", ()),
]


def evaluate(top_k=3, route=True):
    rows = []
    for group, question, state, expected in BENCHMARK:
        result = ask(question, top_k=top_k, route=route)
        expected_ids = set(expected)
        retrieved = {chunk["id"] for chunk in result["candidates"]}
        cited = {chunk["id"] for chunk in result["citations"]}
        rows.append({
            "group": group, "input": question, "state": state, "expected": expected,
            "result": {"state": result["state"], "failureKind": result.get("failureKind")},
            "hit": expected_ids <= retrieved if expected else None,
            "passed": state == result["state"] and cited == expected_ids,
            "noise": len(retrieved - expected_ids),
        })
    return {
        "rows": rows,
        "hits": sum(row["hit"] is True for row in rows),
        "retrievable": sum(row["hit"] is not None for row in rows),
        "passes": sum(row["passed"] for row in rows),
        "total": len(rows),
        "extra": sum(row["noise"] for row in rows),
    }


def metadata():
    labels = {0: "直接查询", 3: "同义改写", 6: "多条件", 9: "免责边界", 14: "信息不足"}
    return {
        "products": {code: product["name"] for code, product in PRODUCTS.items()},
        "scenes": {key: title for key, (title, _) in SCENES.items()},
        "documents": DOCUMENTS,
        "clauses": CHUNKS,
        "examples": [{"label": label, "question": BENCHMARK[index][1]} for index, label in labels.items()],
    }


def browser_dispatch(payload):
    """The worker sends serialized data, while commands remain fixed in Python."""
    request = json.loads(payload)
    operation = request["operation"]
    if operation == "metadata":
        result = metadata()
    elif operation == "evaluate":
        result = {str(top_k): evaluate(top_k, request["route"]) for top_k in TOP_KS}
    elif operation == "ask":
        result = ask(
            request["question"], top_k=request["topK"], route=request["route"],
            simulate_unsupported_draft=request.get("simulate", False),
        )
    else:
        raise ValueError("Unknown demo operation")
    return json.dumps(result, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--top-k", type=int, choices=TOP_KS, default=3)
    parser.add_argument("--no-route", action="store_true")
    parser.add_argument("--evaluate", action="store_true")
    arguments = parser.parse_args()
    if arguments.evaluate:
        result = evaluate(arguments.top_k, not arguments.no_route)
    elif arguments.question:
        result = ask(arguments.question, top_k=arguments.top_k, route=not arguments.no_route)
    else:
        parser.error("Provide a question or --evaluate.")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

