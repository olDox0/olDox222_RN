from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import engine.core.llm_bridge as llm_bridge


@pytest.mark.parametrize(
    ("os_name", "platform", "library_name"),
    [
        ("nt", "win32", "orn.dll"),
        ("posix", "darwin", "liborn.dylib"),
        ("posix", "linux", "liborn.so"),
    ],
)
def test_native_library_discovery_uses_platform_name(
    monkeypatch, tmp_path: Path, os_name: str, platform: str, library_name: str
) -> None:
    project = tmp_path / "project"
    source_dir = project / "engine" / "core"
    native_dir = project / "native"
    source_dir.mkdir(parents=True)
    native_dir.mkdir()
    library = native_dir / library_name
    library.touch()

    monkeypatch.setattr(llm_bridge, "__file__", str(source_dir / "llm_bridge.py"))
    monkeypatch.setattr(llm_bridge, "os", SimpleNamespace(name=os_name))
    monkeypatch.setattr(llm_bridge.sys, "platform", platform)

    assert llm_bridge._find_native_library() == library


def test_forced_native_backend_uses_platform_library_path(
    monkeypatch, tmp_path: Path
) -> None:
    import engine.core.native_backend as native_module

    library = tmp_path / "liborn.so"
    model = tmp_path / "model.gguf"
    library.touch()
    model.touch()
    captured = {}

    class FakeNativeBackend:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)

        def shutdown(self) -> None:
            pass

    monkeypatch.setenv("ORN_NATIVE_BACKEND", "1")
    monkeypatch.setattr(llm_bridge, "_find_native_library", lambda: library)
    monkeypatch.setattr(native_module, "NativeBackend", FakeNativeBackend)

    bridge = llm_bridge.SiCDoxBridge(
        llm_bridge.BridgeConfig(model_path=model)
    )

    assert captured["dll_path"] == library
    bridge.shutdown()
