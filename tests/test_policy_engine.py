import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from insurance_rag.engine import BENCHMARK, CHUNKS, DOCUMENTS, ask, browser_dispatch, evaluate
from insurance_rag.export_browser import BROWSER_ENGINE, browser_source


class InsuranceEngineTests(unittest.TestCase):
    def test_browser_engine_matches_python_source(self):
        self.assertEqual(BROWSER_ENGINE.read_bytes(), browser_source())

    def test_document_ingestion_and_source_limits(self):
        self.assertEqual(len(DOCUMENTS), 3)
        self.assertEqual(len(CHUNKS), 24)
        result = ask("青禾医疗Ｂ的住院报销比例是多少？")
        self.assertEqual(result["state"], "answer")
        self.assertEqual([item["id"] for item in result["citations"]], ["B-01"])
        body = result["citations"][0]["body"]
        for expected in ("70%", "等待期为 60 天", "免责条件", "并发症"):
            self.assertIn(expected, body)
        self.assertTrue(all(item["product"] == "B" for item in result["candidates"]))
        self.assertGreater(result["candidates"][0]["similarity"], 0)

    def test_clarify_missing_or_ambiguous_product(self):
        for question in ("住院报销比例是多少？", "比较 A 和 B 的住院报销比例"):
            with self.subTest(question=question):
                result = ask(question)
                self.assertEqual(result["state"], "clarify")
                self.assertEqual(result["failureKind"], "依据不足")
                self.assertNotIn("context", result)

    def test_missing_knowledge_goes_to_review(self):
        for question in ("A 款保费多少？", "医疗 B 境外住院如何报销？", "意外 C 退保怎么退？"):
            result = ask(question)
            self.assertEqual(result["failureKind"], "数据缺失")
            self.assertEqual(result["citations"], [])

    def test_top_k_collects_all_necessary_clauses(self):
        _, question, _, expected = BENCHMARK[6]
        partial = ask(question, top_k=3)
        self.assertEqual(partial["failureKind"], "召回截断")
        self.assertEqual(partial["citations"], [])
        full = ask(question, top_k=5)
        self.assertEqual(full["state"], "answer")
        self.assertEqual(tuple(item["id"] for item in full["citations"]), expected)

    def test_cross_product_candidates_are_never_cited(self):
        result = ask(BENCHMARK[6][1], top_k=5, route=False)
        self.assertTrue(any(item["product"] != "B" for item in result["candidates"]))
        self.assertEqual(result["state"], "review")
        self.assertEqual(result["citations"], [])

    def test_context_and_injected_draft(self):
        result = ask(BENCHMARK[0][1], simulate_unsupported_draft=True)
        self.assertEqual(result["state"], "review")
        self.assertEqual(result["failureKind"], "生成幻觉（模拟）")
        self.assertEqual(result["citations"], [])
        self.assertIn("全额给付", result["draft"][0]["text"])
        self.assertTrue(all("全额给付" not in item["body"] for item in result["context"]["passages"]))

    def test_benchmark_metrics(self):
        reports = [evaluate(top_k) for top_k in (3, 5, 8)]
        self.assertEqual([report["hits"] for report in reports], [11, 12, 12])
        self.assertEqual([report["passes"] for report in reports], [14, 15, 15])
        self.assertEqual([report["extra"] for report in reports], [11, 16, 19])

    def test_worker_dispatch_uses_exact_input_as_data(self):
        text = f'{BENCHMARK[0][1]}\n"quote"'
        payload = json.dumps({"operation": "ask", "question": text, "topK": 3, "route": True})
        response = json.loads(browser_dispatch(payload))
        self.assertEqual(response["context"]["question"], text)
        self.assertEqual(response["state"], "answer")

    def test_worker_metadata_exposes_exact_source_excerpt(self):
        payload = json.loads(browser_dispatch('{"operation":"metadata"}'))
        documents = {item["product"]: item for item in payload["documents"]}
        self.assertEqual(len(payload["clauses"]), 24)
        for clause in payload["clauses"]:
            source = documents[clause["product"]]
            self.assertEqual(clause["source"], source["title"])
            self.assertIn(clause["body"], source["raw"])


if __name__ == "__main__":
    unittest.main()

