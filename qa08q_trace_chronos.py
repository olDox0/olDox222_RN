import sys
import traceback

original_stdout = sys.stdout


class TraceOutput:
    def write(self, text):
        if "CHRONOS" in text:
            original_stdout.write("\n=== CHRONOS EMITTER ===\n")
            traceback.print_stack(file=original_stdout)
            original_stdout.write("=== END EMITTER ===\n")

        return original_stdout.write(text)

    def flush(self):
        return original_stdout.flush()

    def __getattr__(self, name):
        return getattr(original_stdout, name)


sys.stdout = TraceOutput()

import pytest

raise SystemExit(
    pytest.main([
        "tests",
        "-q",
        "-s",
        "--tb=short",
    ])
)