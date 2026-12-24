"""TR-03C: retomada das repeticoes 4 e 5."""

import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPORT = Path("tr03c_resultado.json")
OUTPUT = Path("tr03c_final.json")


def main():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    config = report["config"]
    results = report["runs"].copy()

    if [r["run"] for r in results] != [1, 2, 3]:
        raise RuntimeError("Historico inicial inesperado.")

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
        raise RuntimeError("Estrutura inesperada em bench_tr03.py")

    for i in (4, 5):
        order = "baseline_first" if i % 2 else "cached_first"
        src = source

        if i % 2 == 0:
            src = src.replace(original, reversed_order, 1)

        output = Path(f"tr03c_run_{i:02d}.json")

        if output.exists():
            raise RuntimeError(f"Arquivo ja existe: {output}")

        args = [
            "--data", config["data"],
            "--samples", str(config["samples"]),
            "--epochs", str(config["epochs"]),
            "--last-layers", str(config["last_layers"]),
            "--threads", str(config["threads"]),
            "--seed", str(config["seed"]),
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

        print(f"\n=== TR-03C: {i}/5 ({order}) ===", flush=True)

        begin = time.perf_counter()

        subprocess.run(
            [sys.executable, "-c", runner, src, *args],
            check=True,
        )

        wall = time.perf_counter() - begin
        data = json.loads(output.read_text(encoding="utf-8"))

        row = {
            "run": i,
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
            "stdev": statistics.stdev(values),
        }

    summary = {
        key: summarize(key)
        for key in (
            "baseline_s", "cached_s", "cache_build_s",
            "speedup", "relative_l2", "rss_mib", "wall_s",
        )
    }

    passed = (
        len(results) >= 5
        and summary["speedup"]["median"] > 1.20
        and summary["relative_l2"]["max"] <= 1e-6
    )

    final = {
        "experiment": "TR-03C",
        "config": {**config, "repeats": 5},
        "runs": results,
        "summary": summary,
        "passed": passed,
    }

    OUTPUT.write_text(
        json.dumps(final, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\n=== RESULTADO FINAL ===")
    print(json.dumps(summary, indent=2))
    print(f"\nAPROVADO: {passed}")
    print(f"Relatorio: {OUTPUT}")


if __name__ == "__main__":
    main()