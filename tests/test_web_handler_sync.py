import sys
import types

from engine.web.handler import ORNHandler


def test_sync_ask_uses_consult_context_without_stream_request_id(monkeypatch):
    calls = []
    responses = []

    class Facade:
        def ask(self, prompt, *, max_tokens):
            calls.append((prompt, max_tokens))
            return "model output"

    class ConsultBridge:
        def is_available(self):
            return True

        def search(self, prompt, limit):
            assert prompt == "question"
            assert limit == 3
            return ["source"]

        def format_context(self, results, max_chars):
            assert results == ["source"]
            assert max_chars == 1200
            return "RAG_CONTEXT"

    module = types.ModuleType("engine.tools.consult_bridge")
    module.ConsultBridge = ConsultBridge
    monkeypatch.setitem(sys.modules, "engine.tools.consult_bridge", module)

    handler = object.__new__(ORNHandler)
    handler.facade = Facade()
    handler._read_json = lambda: {"prompt": "question", "consult": True}
    handler._max_tokens_from = lambda req, prompt: 77
    handler._resolve_auto_search = lambda prompt: ("AUTO_CONTEXT", "source", "https://example.test")
    handler._apply_code_hook = lambda output, task, max_tokens: output
    handler._send_json = lambda payload: responses.append(payload)

    handler._handle_ask_sync()

    assert calls == [
        ("AUTO_CONTEXT\nRAG_CONTEXT\n[TASK]\nquestion", 77)
    ]
    assert responses == [{
        "output": "model output",
        "elapsed_s": 0,
        "error": None,
        "source": "source",
        "source_url": "https://example.test",
    }]
