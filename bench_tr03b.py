"""TR-03B: reproducibilidade do cache de prefixo congelado."""

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--repeats", type=int, default=5)
    p.add_argument("--samples", type=int, default=10)
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--last-layers", type=int, default=8)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", default="tr03b_resultado.json")
    a = p.parse_args()

    if a.repeats < 1:
        p.error("repeats deve ser positivo")

    source = Path("bench_tr03.py").read_text(
        encoding="utf-8-sig"
    )

    original = (
        "        baseline, bp = run(False)\n"
        "        cached, cp = run(True)"
    )

    reversed_order = (
        "        cached, cp = run(True)\n"
        "        baseline, bp = run(False)"
    )

    if source.count(original) != 1:
        raise RuntimeError(
            "Estrutura inesperada em bench_tr03.py"
        )

    results = []

    for i in range(a.repeats):
        order = "baseline_first" if i % 2 == 0 else "cached_first"

        print(
            f"\n=== TR-03B: {i + 1}/{a.repeats} "
            f"({order}) ===",
            flush=True,
        )

        src = source
        if i % 2:
            src = src.replace(original, reversed_order, 1)

        output = Path(f"tr03b_run_{i + 1:02d}.json")

        args = [
            "--data", a.data,
            "--samples", str(a.samples),
            "--epochs", str(a.epochs),
            "--last-layers", str(a.last_layers),
            "--threads", str(a.threads),
            "--seed", str(a.seed),
            "--dropout", "0",
            "--out", str(output),
        ]

        runner = (
            "import sys\n"
            "src = sys.argv[1]\n"
            "sys.argv = ['bench_tr03.py'] + sys.argv[2:]\n"
            "exec(compile(src, 'bench_tr03.py', 'exec'), "
            "{'__name__': '__main__'})\n"
        )

        begin = time.perf_counter()

        subprocess.run(
            [sys.executable, "-c", runner, src, *args],
            check=True,
        )

        wall = time.perf_counter() - begin

        data = json.loads(output.read_text(encoding="utf-8"))

        row = {
            "run": i + 1,
            "order": order,
            "baseline_s": data["baseline"]["elapsed_s"],
            "cached_s": data["cached"]["elapsed_s"],
            "cache_build_s": data["cache_build_s"],
            "speedup": data["speedup_including_cache"],
            "relative_l2": data["parameter_relative_l2"],
            "rss_mib": data["rss_peak_sampled_mib"],
            "wall_s": wall,
        }

        results.append(row)

        print(
            f"Speedup: {row['speedup']:.3f}x | "
            f"L2: {row['relative_l2']:.9g} | "
            f"RAM: {row['rss_mib']:.1f} MiB",
            flush=True,
        )

    def summarize(key):
        values = [r[key] for r in results]
        return {
            "median": statistics.median(values),
            "min": min(values),
            "max": max(values),
            "mean": statistics.mean(values),
            "stdev": (
                statistics.stdev(values)
                if len(values) > 1 else 0.0
            ),
        }

    summary = {
        key: summarize(key)
        for key in (
            "baseline_s",
            "cached_s",
            "cache_build_s",
            "speedup",
            "relative_l2",
            "rss_mib",
            "wall_s",
        )
    }

    passed = (
        len(results) >= 5
        and summary["speedup"]["median"] > 1.20
        and summary["relative_l2"]["max"] <= 1e-6
    )

    report = {
        "experiment": "TR-03B",
        "config": vars(a),
        "runs": results,
        "summary": summary,
        "passed": passed,
    }

    Path(a.out).write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\n=== RESULTADO CONSOLIDADO ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\nAPROVADO: {passed}")
    print(f"Relatorio: {a.out}")


if __name__ == "__main__":
    main()