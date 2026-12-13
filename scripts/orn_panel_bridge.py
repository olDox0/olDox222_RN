#!/usr/bin/env python3
"""Ponte Lua -> ORN. v4: --direct (NativeLLMBridge in-process) | server (8371)."""
import argparse, inspect, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _status_payload() -> dict:
    try:
        from engine.tools.server_client import is_server_online
        return {"online": bool(is_server_online())}
    except Exception as e:
        return {"online": False, "reason": f"{type(e).__name__}: {e}"[:200]}


def _direct_model_path() -> str:
    try:
        from engine.training.registry import ModelRegistry
        reg = ModelRegistry()
        entry = reg.get(reg.active_alias() or "qwen2.5-coder-q2k")
        if entry is not None and Path(entry.path).exists():
            return str(entry.path)
    except Exception:
        pass
    return "models/sicdox/qwen2.5-coder-0.5b-instruct-q2_k.gguf"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--req"); ap.add_argument("--resp")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--direct", action="store_true")
    ap.add_argument("--tokens", type=int, default=256)
    a = ap.parse_args()

    if a.status:
        Path(a.resp).write_text(json.dumps(_status_payload()), encoding="utf-8")
        return 0

    try:
        prompt = Path(a.req).read_text(encoding="utf-8", errors="replace")
        if a.direct:
            from engine.core.llm_bridge_native import NativeLLMBridge
            br = NativeLLMBridge(_direct_model_path(), n_ctx=4096)
            text = br.generate(prompt, max_tokens=a.tokens)
            if not text:
                text = "ERROR: resposta vazia (direct)"
            Path(a.resp).write_text(text, encoding="utf-8")
            return 0
        from engine.tools import server_client
        kw = {}
        sig = inspect.signature(server_client.query)
        if "max_tokens" in sig.parameters:
            kw["max_tokens"] = a.tokens
        elif "tokens" in sig.parameters:
            kw["tokens"] = a.tokens
        res = server_client.query(prompt, **kw)
        if res is None:
            text = "ERROR: query=None (servidor offline ou timeout)"
        elif isinstance(res, dict):
            err = res.get("error")
            if err:
                tb = res.get("traceback") or ""
                last_tb = str(tb).strip().splitlines()[-1][:200] if tb else ""
                text = "ERROR: servidor: " + str(err)[:200]
                if last_tb:
                    text += " | tb: " + last_tb
            else:
                text = res.get("output")
                if text is None:
                    text = res.get("text")
                if text is None:
                    text = ("ERROR: chaves inesperadas: "
                            + ",".join(sorted(res.keys()))[:200])
        else:
            text = str(res)
        if not text:
            text = "ERROR: resposta vazia do servidor"
        Path(a.resp).write_text(text, encoding="utf-8")
    except Exception as e:
        Path(a.resp).write_text("ERROR: " + str(e)[:300], encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
