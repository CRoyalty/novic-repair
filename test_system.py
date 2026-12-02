"""Behavioral checks for custom code, controlled comparisons, and provider plumbing."""

import io
import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from html.parser import HTMLParser
from unittest.mock import patch

from analyze_results import summarize
from app import WorkbenchServer, comparison_action, repair_action
from model_adapter import ProviderError, generate, prepare_request, unpack_response
from safe_python import BudgetExceeded, Unsupported, check, run
from workflow import (
    ROOT, UserInputError, demo_response, evaluate, load_tasks, make_messages,
    parse_response, task_from_input, test_report,
)


def sample_body():
    task = load_tasks()[0]
    return {"code": task["buggy_code"], "context": task["specification"],
            "examples": task["visible_tests"], "dataset_id": task["id"]}


class WorkflowTests(unittest.TestCase):
    def test_authored_data_reference_and_fault_checks(self):
        self.assertEqual(len(load_tasks()), 25)
        for task in load_tasks():
            cases = task["visible_tests"] + task["heldout_tests"]
            self.assertTrue(check(task["reference_code"], cases)["all_passed"])
            self.assertFalse(check(task["buggy_code"], cases)["all_passed"])

    def test_custom_code_is_accepted(self):
        task = task_from_input({"code": "def total(values):\n    return 0\n", "context": "Sum the list."})
        self.assertEqual(task["split"], "ad_hoc")
        self.assertNotIn("reference_code", task)

    def test_short_scripts_are_accepted_for_model_prompt(self):
        task = task_from_input({"code": "count = 1\nprint(count)\n", "context": "Count something."})
        self.assertIn("print(count)", make_messages(task)[1]["content"])

    def test_custom_function_keeps_its_name(self):
        self.assertEqual(run("def count_even(values):\n    return len(values)\n", [[1, 2]]), 2)

    def test_modified_sample_loses_reference_and_hidden_tests(self):
        body = sample_body()
        body["code"] = body["code"].replace("count = 1", "count = 2")
        task = task_from_input(body)
        self.assertEqual(task["heldout_tests"], [])
        self.assertNotIn("fault_line", task)

    def test_context_only_condition_contains_code_not_task(self):
        task = load_tasks()[0]
        task["specification"] = "SECRET_TASK_DESCRIPTION"
        messages = make_messages(task, "code_only_preserve")
        payload = json.loads(messages[1]["content"].split("INPUT\n")[1])
        self.assertEqual(list(payload), ["original_code"])
        self.assertNotIn("SECRET_TASK_DESCRIPTION", json.dumps(messages))

    def test_primary_comparison_keeps_instructions_constant(self):
        task = load_tasks()[0]
        a = make_messages(task, "code_only_preserve")
        b = make_messages(task, "context_preserve")
        self.assertEqual(a[0], b[0])
        self.assertEqual(a[1]["content"].split("INPUT\n")[0], b[1]["content"].split("INPUT\n")[0])

    def test_secondary_comparison_keeps_context_constant(self):
        task = load_tasks()[0]
        a = make_messages(task, "context_standard")
        b = make_messages(task, "context_preserve")
        self.assertEqual(a[1]["content"].split("INPUT\n")[1], b[1]["content"].split("INPUT\n")[1])
        self.assertNotEqual(a[1]["content"].split("INPUT\n")[0], b[1]["content"].split("INPUT\n")[0])

    def test_no_reference_or_hidden_test_leak(self):
        task = load_tasks()[0]
        task.update(reference_code="SECRET_REPAIR", heldout_tests="SECRET_TEST", fault_line=987654)
        for condition in ["code_only_standard", "context_standard", "code_only_preserve", "context_preserve"]:
            prompt = json.dumps(make_messages(task, condition))
            self.assertNotIn("SECRET", prompt)
            self.assertNotIn("987654", prompt)

    def test_no_tests_is_unknown_not_success(self):
        report = test_report("def total(values):\n    return 0\n", [])
        self.assertEqual(report["status"], "not_tested")
        self.assertIsNone(report["all_passed"])

    def test_script_checks_are_reported_as_unsupported(self):
        report = test_report("print(2)\n", [{"args": [], "expected": 2}])
        self.assertEqual(report["status"], "unsupported")
        self.assertIsNone(report["all_passed"])

    def test_demo_does_not_pretend_to_fix_custom_code(self):
        task = task_from_input({"code": "def x(n): return 0", "context": "Return n"})
        with self.assertRaisesRegex(UserInputError, "connect a model"):
            demo_response(task)

    def test_syntax_error_is_clear(self):
        with self.assertRaisesRegex(UserInputError, "line 1"):
            task_from_input({"code": "def broken("})

    def test_input_size_is_bounded(self):
        with self.assertRaises(UserInputError):
            task_from_input({"code": "x = 1\n" * 101})

    def test_unsafe_syntax_is_not_executed(self):
        report = test_report("def x(n):\n    return open('private')\n", [{"args": [1], "expected": 1}])
        self.assertEqual(report["status"], "unsupported")

    def test_infinite_loop_has_a_budget(self):
        with self.assertRaises(BudgetExceeded):
            run("def x(n):\n    while True:\n        pass\n", [0])

    def test_response_can_request_more_context(self):
        response = parse_response({"status": "needs_context", "faulty_line": None,
                                   "repaired_code": "def f(n): return n", "explanation": "What should f compute?"})
        self.assertEqual(response["status"], "needs_context")

    def test_malformed_model_response_is_rejected(self):
        for raw in ["not json", "{}", {"repaired_code": "x", "explanation": "x", "faulty_line": True}]:
            with self.assertRaises((ValueError, TypeError)):
                parse_response(raw)

    def test_live_action_can_repair_custom_function_via_mock(self):
        raw = json.dumps({"faulty_line": 2, "repaired_code": "def total(values):\n    return sum(values)\n",
                          "explanation": "Sum the list rather than returning zero."})
        body = {"code": "def total(values):\n    return 0\n", "context": "Sum the list.",
                "examples": [{"args": [[1, 2]], "expected": 3}], "mode": "live", "model": "mock-model"}
        with patch("app.generate", return_value=(raw, {"requested_model": "mock-model"})):
            record = repair_action(body, {"keys": {}, "models": {}})
        self.assertEqual(record["source"], "live_llm")
        self.assertTrue(record["visible"]["all_passed"])
        self.assertIsNone(record["heldout"]["all_passed"])

    def test_prompt_comparison_does_not_call_provider(self):
        with patch("app.generate") as generate_mock:
            result = comparison_action({**sample_body(), "comparison": "context"}, {"keys": {}, "models": {}})
            generate_mock.assert_not_called()
        self.assertEqual(len(result["conditions"]), 2)
        self.assertNotIn("record", result["conditions"][0])

    def test_reference_demo_has_honest_source(self):
        record = repair_action({**sample_body(), "mode": "demo"}, {"keys": {}, "models": {}})
        self.assertEqual(record["source"], "authored_example_demo")
        self.assertIsNone(record["condition"])

    def test_analysis_excludes_demos_and_prepared_prompts(self):
        result = summarize([{"source": "authored_example_demo"}, {"source": "prepared_prompt_only"}])
        self.assertEqual(result["groups"], [])


class ProviderTests(unittest.TestCase):
    def test_all_provider_requests_use_documented_shapes(self):
        messages = make_messages(load_tasks()[0])
        for provider in ["openai", "anthropic", "gemini"]:
            request, settings = prepare_request(provider, "mock-model", messages, "fake-test-key")
            payload = json.loads(request.data)
            self.assertNotIn("fake-test-key", json.dumps(settings))
            if provider == "openai": self.assertEqual(payload["messages"], messages)
            if provider == "anthropic": self.assertEqual(payload["system"], messages[0]["content"])
            if provider == "gemini": self.assertIn("systemInstruction", payload)

    def test_all_provider_responses_are_normalized(self):
        fixtures = {
            "openai": {"choices": [{"message": {"content": "answer"}, "finish_reason": "stop"}], "model": "m"},
            "anthropic": {"content": [{"type": "text", "text": "answer"}], "model": "m"},
            "gemini": {"candidates": [{"content": {"parts": [{"text": "answer"}]}}], "modelVersion": "m"},
        }
        for provider, payload in fixtures.items():
            text, metadata = unpack_response(provider, payload)
            self.assertEqual(text, "answer")
            self.assertEqual(metadata["returned_model"], "m")

    def test_missing_key_is_an_explicit_error(self):
        with self.assertRaises(ProviderError):
            prepare_request("openai", "mock-model", make_messages(load_tasks()[0]), None)

    def test_http_failure_does_not_silently_use_demo(self):
        error = urllib.error.HTTPError("test", 429, "quota", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(ProviderError, "429"):
                generate("openai", "mock-model", make_messages(load_tasks()[0]), {"openai": "fake-test-key"})

    def test_credential_never_enters_output_metadata(self):
        payload = {"choices": [{"message": {"content": "{}"}}], "model": "mock-model"}
        with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(payload).encode())):
            _, metadata = generate("openai", "mock-model", make_messages(load_tasks()[0]), {"openai": "fake-test-key"})
        self.assertNotIn("fake-test-key", json.dumps(metadata))


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = WorkbenchServer(("127.0.0.1", 0))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        with urllib.request.urlopen(cls.base + "/api/bootstrap") as response:
            cls.bootstrap = json.load(response)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, path, body, token=True):
        headers = {"Content-Type": "application/json"}
        if token: headers["X-Workbench-Token"] = self.bootstrap["token"]
        request = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(request) as response:
            return json.load(response)

    def test_bootstrap_has_samples_but_no_answer_keys(self):
        self.assertEqual(len(self.bootstrap["tasks"]), 25)
        self.assertNotIn("reference_code", self.bootstrap["tasks"][0])

    def test_frontend_assets_are_served(self):
        for path, expected in [("/", "text/html"), ("/app.js", "text/javascript"), ("/styles.css", "text/css")]:
            with urllib.request.urlopen(self.base + path) as response:
                self.assertIn(expected, response.headers["Content-Type"])

    def test_demo_endpoint_returns_checks(self):
        record = self.post("/api/repair", {**sample_body(), "mode": "demo"})
        self.assertTrue(record["heldout"]["all_passed"])

    def test_request_without_local_token_is_denied(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.post("/api/repair", sample_body(), token=False)
        self.assertEqual(caught.exception.code, 403)

    def test_model_settings_response_does_not_return_key(self):
        result = self.post("/api/configure", {"provider": "openai", "model": "mock-model", "api_key": "fake-test-key"})
        self.assertTrue(result["configured"])
        self.assertNotIn("fake-test-key", json.dumps(result))


if __name__ == "__main__":
    unittest.main(verbosity=2)
