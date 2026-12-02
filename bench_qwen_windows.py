import time
import statistics
import importlib.metadata

from llama_cpp import Llama, llama_cpp as api

try:
    import psutil
except ImportError:
    psutil = None


MODEL = (
    r"C:\Users\Victor Alexandre\Documents\ORN_proj"
    r"\models\sicdox\qwen2.5-coder-0.5b-instruct-q2_k.gguf"
)

messages = [
    {
        "role": "system",
        "content": "You are a concise programming assistant."
    },
    {
        "role": "user",
        "content": (
            "Write a Python function that calculates factorial iteratively. "
            "Explain the loop and demonstrate factorial(5)."
        )
    }
]

print("BACKEND_VERSION:", importlib.metadata.version("llama-cpp-python"))

system_info = api.llama_print_system_info()
print("CPU_BACKEND:", system_info.decode() if isinstance(system_info, bytes) else system_info)

print("CONTEXT: 1024")
print("BATCH: 32")
print("UBATCH: 32")
print("THREADS: 2")
print("MAX_TOKENS: 64")
print("WARMUP: 1")
print("MEASURED_RUNS: 3", flush=True)

start = time.perf_counter()

llm = Llama(
    model_path=MODEL,
    n_ctx=1024,
    n_batch=32,
    n_ubatch=32,
    n_threads=2,
    n_threads_batch=2,
    n_gpu_layers=0,
    use_mmap=True,
    use_mlock=False,
    seed=42,
    verbose=False,
)

init_time = time.perf_counter() - start

print("PYTHON_INIT_SECONDS:", round(init_time, 3))
print("CHAT_FORMAT:", llm.chat_format, flush=True)


def run(label):
    llm.reset()
    api.llama_perf_context_reset(llm.ctx)

    start = time.perf_counter()

    result = llm.create_chat_completion(
        messages=messages,
        max_tokens=64,
        temperature=0.0,
        seed=42,
    )

    wall = time.perf_counter() - start

    perf = api.llama_perf_context(llm.ctx)
    usage = result["usage"]
    choice = result["choices"][0]

    generated = usage["completion_tokens"]

    if generated == 0 or not choice["message"]["content"]:
        raise RuntimeError(f"{label}: geração vazia")

    prefill = (
        perf.n_p_eval * 1000 / perf.t_p_eval_ms
        if perf.t_p_eval_ms > 0 else 0
    )

    decode = (
        perf.n_eval * 1000 / perf.t_eval_ms
        if perf.t_eval_ms > 0 else 0
    )

    request = generated / wall

    print(
        f"{label}: "
        f"prompt={usage['prompt_tokens']} "
        f"generated={generated} "
        f"prefill={prefill:.3f} tok/s "
        f"decode={decode:.3f} tok/s "
        f"request={request:.3f} tok/s "
        f"wall={wall:.3f}s "
        f"finish={choice['finish_reason']}",
        flush=True,
    )

    return prefill, decode, request


print("\nWARMUP", flush=True)
run("WARMUP")

print("\nMEASUREMENTS", flush=True)

samples = []

for i in range(1, 4):
    samples.append(run(f"RUN_{i}"))

print("\n--- SUMMARY ---")

for index, name in enumerate(["PREFILL", "DECODE", "REQUEST"]):
    values = [sample[index] for sample in samples]

    print(f"{name}_MEAN_TPS:", round(statistics.mean(values), 3))
    print(f"{name}_MEDIAN_TPS:", round(statistics.median(values), 3))

if psutil:
    process = psutil.Process()
    rss = process.memory_info().rss / 1024 / 1024
    print("PROCESS_RSS_AFTER_RUN_MIB:", round(rss, 1))
else:
    print("PROCESS_RSS: psutil unavailable")

print("BENCHMARK_OK")