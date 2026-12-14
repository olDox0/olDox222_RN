from engine.web.stream_cache import StreamCache


def test_stream_cache_start_append_finish_get() -> None:
    cache = StreamCache()
    request_id = cache.start("abc", 123)
    assert request_id

    idx0 = cache.append(request_id, "hel")
    idx1 = cache.append(request_id, "lo")
    assert idx0 == 0
    assert idx1 == 1

    cache.finish(request_id, "hello", 1.5, error=None)
    item = cache.get(request_id)
    assert item is not None
    assert item["output"] == "hello"
    assert item["chunks"] == ["hel", "lo"]
    assert item["done"] is True
    assert item["elapsed_s"] == 1.5


def test_stream_cache_prune_expired() -> None:
    cache = StreamCache(ttl_s=10)
    request_id = cache.start("old", 8)
    item = cache.get(request_id)
    assert item is not None

    old_now = float(item["created_at"]) + 11
    cache._prune(now=old_now)

    assert cache.get(request_id) is None


def test_stream_cache_caps_chunks_and_output() -> None:
    cache = StreamCache(max_chunks=3, max_output_chars=5)
    request_id = cache.start("cap", 8)

    for chunk in ("ab", "cd", "ef", "gh"):
        cache.append(request_id, chunk)

    item = cache.get(request_id)
    assert item is not None
    assert item["chunks"] == ["cd", "ef", "gh"]
    assert item["output"] == "defgh"
    assert item["truncated"] is True
