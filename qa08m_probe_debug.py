import pytest


class ProbeDebug:
    def pytest_runtest_makereport(self, item, call):
        if call.when != "call":
            return

        if "test_probe_cli" not in item.nodeid:
            return

        if call.excinfo:
            print("\n=== PROBE FAILURE ===")
            print("TEST:", item.nodeid)
            print("ERROR:", call.excinfo.value)
            print("=====================")


if __name__ == "__main__":
    raise SystemExit(
        pytest.main(
            ["tests", "-q", "-s", "--tb=short"],
            plugins=[ProbeDebug()],
        )
    )