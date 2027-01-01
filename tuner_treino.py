"""Tuner de treino LoRA em CPU: acha a configuração mais rápida desta máquina.

Cada configuração treina poucos passos num processo separado, com as mesmas
amostras. A busca é por etapas: primeiro threads e núcleos, depois a loss, depois
quantas camadas treinar e por fim o cache. No final repete a primeira medida,
para mostrar quanto a máquina mudou de velocidade durante o teste.

Uso (na pasta do ORN, na tomada):
  python tuner_treino.py --data data\\processed\\qwen_cot_v2\\train.jsonl --model Qwen/Qwen2.5-Coder-0.5B-Instruct
  ... --sustentado 6     treina 6 min com a melhor configuração, minuto a minuto

Saídas: tuner_resultado.csv e tuner_melhor.json
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

CAMPOS = ["nome", "s_passo", "leitura_s", "ida_s", "volta_s", "otimizador_s", "tokens_s",
          "ram_mb", "cache_s_amostra", "carga_s", "sonda_ms", "erro"]


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", help="train.jsonl no formato messages")
    p.add_argument("--model", default="HuggingFaceTB/SmolLM2-135M-Instruct")
    p.add_argument("--passos", type=int, default=4, help="passos medidos por configuração")
    p.add_argument("--max-len", type=int, default=512)
    p.add_argument("--orcamento", type=float, default=10, help="minutos disponíveis para um treino")
    p.add_argument("--pausa", type=float, default=15, help="segundos de descanso entre configurações")
    p.add_argument("--sustentado", type=float, default=0, help="minutos contínuos com a melhor")
    p.add_argument("--so-threads", action="store_true",
                   help="compara só threads e núcleos (teste curto)")
    p.add_argument("--saida", default=".", help="pasta dos resultados")
    p.add_argument("--filho", help=argparse.SUPPRESS)
    return p.parse_args(argv)


# ---------------------------------------------------------------- um processo por configuração

def carregar_amostras(caminho, tokenizer, max_len, quantas):
    """Amostras de tamanhos variados, iguais para todas as configurações."""
    cab = tokenizer("<|im_start|>assistant\n", add_special_tokens=False)["input_ids"]
    n, todas = len(cab), []
    with open(caminho, encoding="utf-8") as fh:
        for linha in fh:
            if not linha.strip():
                continue
            texto = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n"
                            for m in json.loads(linha)["messages"])
            ids = tokenizer(texto, add_special_tokens=False)["input_ids"][:max_len]
            inicio = next((i + n for i in range(len(ids) - n - 1, -1, -1) if ids[i:i + n] == cab), None)
            if inicio is not None:  # resposta cortada fica de fora
                todas.append((ids, inicio))
    if not todas:
        raise SystemExit(f"nenhuma amostra com resposta dentro de {max_len} tokens em {caminho}")
    todas.sort(key=lambda a: len(a[0]))
    quantas = min(quantas, len(todas))
    return [todas[int((i + 0.5) * len(todas) / quantas)] for i in range(quantas)], len(todas)


def medir(cfg):
    proc = psutil.Process()
    if cfg["cpus"]:
        proc.cpu_affinity(cfg["cpus"])  # antes de o torch criar as threads

    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from torch import nn
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.manual_seed(42)
    if cfg["threads"]:
        torch.set_num_threads(cfg["threads"])
    t = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(cfg["model"])
    model = AutoModelForCausalLM.from_pretrained(cfg["model"], dtype=torch.float32)
    total = model.config.num_hidden_layers
    treinadas = min(cfg["camadas"] or total, total)
    primeira = total - treinadas
    model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=cfg["dropout"],
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        layers_to_transform=list(range(primeira, total)),
    ))
    carga = time.perf_counter() - t
    model.train()
    amostras, _ = carregar_amostras(cfg["data"], tokenizer, cfg["max_len"], cfg["passos"] + 1)

    cache_s, guardados, tmp = None, None, None
    if cfg["cache"] and primeira:
        corpo = model.get_base_model().model
        camadas, norma = corpo.layers, corpo.norm
        corpo.layers, corpo.norm = camadas[:primeira], nn.Identity()
        tmp = tempfile.TemporaryDirectory()
        guardados, t = [], time.perf_counter()
        for i, (ids, _) in enumerate(amostras):
            with torch.no_grad():
                oculto = corpo(input_ids=torch.tensor([ids]), use_cache=False).last_hidden_state
            arq = Path(tmp.name, f"{i}.pt")
            torch.save(oculto.clone(), arq)
            guardados.append(arq)
        cache_s = (time.perf_counter() - t) / len(amostras)
        corpo.layers, corpo.norm = camadas[primeira:], norma

    otim = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=5e-5)
    etapas = dict.fromkeys(("leitura_s", "ida_s", "volta_s", "otimizador_s"), 0.0)
    tokens, medidos = 0, 0
    # a primeira amostra só aquece; se houver poucas, elas se repetem
    for passo in range(cfg["passos"] + 1):
        i = passo % len(amostras)
        ids, inicio = amostras[i]
        t0 = time.perf_counter()
        if guardados:
            entrada = {"inputs_embeds": torch.load(guardados[i])}
        else:
            entrada = {"input_ids": torch.tensor([ids])}
        t1 = time.perf_counter()
        manter = len(ids) - inicio + 1 if cfg["so_resposta"] else len(ids)
        alvo = torch.tensor(ids[len(ids) - manter + 1:])
        logits = model(**entrada, logits_to_keep=manter, use_cache=False).logits
        perda = nn.functional.cross_entropy(logits[0, :-1], alvo)
        t2 = time.perf_counter()
        perda.backward()
        t3 = time.perf_counter()
        otim.step()
        otim.zero_grad()
        t4 = time.perf_counter()
        if passo:
            for nome, seg in zip(etapas, (t1 - t0, t2 - t1, t3 - t2, t4 - t3)):
                etapas[nome] += seg
            tokens += len(ids)
            medidos += 1

    x = torch.ones(320, 576)
    y = torch.ones(576, 1536)
    tempos = []
    for _ in range(5):
        t = time.perf_counter()
        torch.mm(x, y)
        tempos.append(time.perf_counter() - t)
    mem = proc.memory_info()
    pico = getattr(mem, "peak_wset", 0)
    if not pico:
        import resource
        pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    if tmp:
        tmp.cleanup()
    soma = sum(etapas.values())
    res = {k: round(v / medidos, 4) for k, v in etapas.items()}
    res.update(s_passo=round(soma / medidos, 4), tokens_s=round(tokens / soma, 1),
               ram_mb=round(pico / 2**20), carga_s=round(carga, 1),
               cache_s_amostra=None if cache_s is None else round(cache_s, 4),
               sonda_ms=round(1000 * sorted(tempos)[2], 2), camadas_total=total,
               threads_usadas=torch.get_num_threads())
    return res


# ---------------------------------------------------------------- busca

def opcoes_de_cpu(logicos, fisicos):
    """(nome, threads, núcleos). None/0 = deixar como o torch escolhe."""
    opcoes = [("padrão do torch", 0, None), ("1 thread presa", 1, [0])]
    if logicos >= 4:  # vale para CPUs híbridas: não dá para deduzir os pares pela contagem
        opcoes.append(("2 threads nos processadores 0 e 2", 2, [0, 2]))
        opcoes.append(("2 threads nos processadores 0 e 1", 2, [0, 1]))
    elif logicos >= 2:
        opcoes.append(("2 threads presas (0,1)", 2, [0, 1]))
    return opcoes


def rodar(cfg, resultados, args):
    print(f"-> {cfg['nome']} ...", flush=True)
    if resultados:
        time.sleep(args.pausa)
    p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--filho", json.dumps(cfg)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    linha = next((l for l in p.stdout.splitlines() if l.startswith("RESULTADO ")), None)
    if linha:
        res = json.loads(linha[len("RESULTADO "):])
        print(f"   {res['s_passo']:.2f} s/passo | RAM {res['ram_mb']} MB", flush=True)
    else:
        erro = (p.stderr.strip().splitlines() or ["sem saída"])[-1]
        res = {"erro": erro[:200]}
        print(f"   [falhou] {erro[:200]}", flush=True)
    res["nome"], res["cfg"] = cfg["nome"], cfg
    resultados.append(res)
    gravar(resultados, args.saida,
           "tuner_threads.csv" if args.so_threads else "tuner_resultado.csv")  # Ctrl+C não perde o que já foi medido
    return res


def gravar(resultados, pasta, nome="tuner_resultado.csv"):
    with open(Path(pasta, nome), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, CAMPOS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(resultados)


def melhor(resultados):
    validos = [r for r in resultados if "s_passo" in r]
    if not validos:
        raise SystemExit("nenhuma configuração rodou; veja os erros acima")
    return min(validos, key=lambda r: r["s_passo"])


def buscar(args, n_amostras):
    base = {"model": args.model, "data": args.data, "passos": args.passos, "max_len": args.max_len,
            "threads": 0, "cpus": None, "camadas": 0, "so_resposta": False, "dropout": 0.05,
            "cache": False}
    res = []
    for nome, threads, cpus in opcoes_de_cpu(psutil.cpu_count() or 1, psutil.cpu_count(False) or 1):
        rodar({**base, "nome": nome, "threads": threads, "cpus": cpus}, res, args)
    hoje = res[0]
    atual = melhor(res)["cfg"]

    atual = {**atual, "so_resposta": True, "dropout": 0.0}
    rodar({**atual, "nome": "+ loss só na resposta, dropout 0"}, res, args)
    total = next((r["camadas_total"] for r in res if "camadas_total" in r), 0)
    for n in (8, 4):
        if n < total:
            rodar({**atual, "nome": f"+ só as últimas {n} camadas", "camadas": n}, res, args)
    for n in (8, 4):
        if n < total:
            rodar({**atual, "nome": f"+ últimas {n} camadas com cache", "camadas": n, "cache": True}, res, args)
    controle = rodar({**hoje["cfg"], "nome": "controle (repete a primeira)"}, res, args)
    relatorio(res, hoje, controle, n_amostras, args)
    return res


def relatorio(res, hoje, controle, n_amostras, args):
    print(f"\n{'configuração':<36}{'s/passo':>8}{'ida':>7}{'volta':>7}{'RAM MB':>8}{f'passos em {args.orcamento:g} min':>17}")
    for r in res:
        if "s_passo" not in r:
            print(f"{r['nome']:<36}  falhou")
            continue
        print(f"{r['nome']:<36}{r['s_passo']:>8.2f}{r['ida_s']:>7.2f}{r['volta_s']:>7.2f}"
              f"{r['ram_mb']:>8}{int(args.orcamento * 60 / r['s_passo']):>17}")

    escolhido = melhor([r for r in res if r is not controle])
    inteiro = melhor([r for r in res if r is not controle and not r["cfg"]["camadas"]])
    print()
    for titulo, r in (("Mais rápida treinando o modelo todo", inteiro), ("Mais rápida de todas", escolhido)):
        extra = n_amostras * (r.get("cache_s_amostra") or 0)
        epoca = (n_amostras * r["s_passo"] + extra) / 60
        print(f"{titulo}: {r['nome']}\n  {n_amostras} amostras, 1 época: {epoca:.1f} min"
              + (f" (inclui {extra / 60:.1f} min de cache, só na 1ª vez)" if extra else ""))
    if escolhido["cfg"]["camadas"]:
        print("Atenção: treinar menos camadas muda o que o modelo aprende; confira a qualidade.")
    if "s_passo" in hoje and "s_passo" in controle:
        deriva = controle["s_passo"] / hoje["s_passo"] - 1
        print(f"Controle: {deriva:+.0%} em relação à primeira medida.", end=" ")
        print("A máquina oscilou; diferenças menores que isso não valem." if abs(deriva) > 0.15
              else "Medidas comparáveis.")
    Path(args.saida, "tuner_melhor.json").write_text(
        json.dumps({"modelo_todo": inteiro, "mais_rapida": escolhido}, ensure_ascii=False, indent=2),
        encoding="utf-8")


def comparar_threads(args):
    base = {"model": args.model, "data": args.data, "passos": args.passos, "max_len": args.max_len,
            "so_resposta": True, "dropout": 0.0}
    opcoes = [("padrão do torch", 0, None)]
    if (psutil.cpu_count() or 1) >= 4:
        opcoes.append(("2 threads em 0,2", 2, [0, 2]))
    res = []
    for camadas, cache, rotulo in ((4, True, "4 camadas com cache"), (0, False, "modelo todo")):
        for nome, threads, cpus in opcoes:
            rodar({**base, "nome": f"{rotulo}, {nome}", "threads": threads, "cpus": cpus,
                   "camadas": camadas, "cache": cache}, res, args)
    controle = rodar({**res[0]["cfg"], "nome": "controle (repete a primeira)"}, res, args)
    print()
    for r in res:
        print(f"{r['nome']:<46}" + (f"{r['s_passo']:>7.2f} s/passo" if "s_passo" in r else "  falhou"))
    if "s_passo" in res[0] and "s_passo" in controle:
        print(f"Controle: {controle['s_passo'] / res[0]['s_passo'] - 1:+.0%}")
    v = melhor(res[:len(opcoes)])
    nucleos = ",".join(map(str, v["cfg"]["cpus"] or []))
    print("\nTreino de teste com a melhor opção (4 camadas com cache):")
    print(f'python treino_rapido.py --data {args.data} --model {args.model} --samples 0 --epochs 1 '
          f'--last-layers 4 --max-len {args.max_len} --lr 2e-4 --threads {v["threads_usadas"]} '
          f'--cpus "{nucleos}" --out data\\training\\marcador_v2')


def sustentar(args, cfg):
    """Blocos curtos seguidos, sem pausa, para ver a lentidão por calor."""
    fim, inicio, linhas = time.time() + args.sustentado * 60, time.time(), []
    passos = 10
    print(f"\nSustentado: {args.sustentado:g} min com '{cfg['nome']}'")
    while time.time() < fim:
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--filho",
                            json.dumps({**cfg, "passos": passos})],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        linha = next((l for l in p.stdout.splitlines() if l.startswith("RESULTADO ")), None)
        if not linha:
            print("   [falhou] " + (p.stderr.strip().splitlines() or ["sem saída"])[-1])
            break
        r = json.loads(linha[len("RESULTADO "):])
        passos = max(5, min(200, int(60 / r["s_passo"])))  # blocos de ~1 min
        linhas.append(((time.time() - inicio) / 60, r["s_passo"], r["sonda_ms"]))
        print(f"   minuto {linhas[-1][0]:4.1f}: {r['s_passo']:.2f} s/passo | sonda {r['sonda_ms']:.1f} ms", flush=True)
    Path(args.saida, "tuner_sustentado.csv").write_text(
        "minuto;s_passo;sonda_ms\n" + "".join(f"{m:.2f};{s};{o}\n" for m, s, o in linhas), encoding="utf-8")


def main(argv=None):
    args = parse_args(argv)
    if args.filho:
        print("RESULTADO " + json.dumps(medir(json.loads(args.filho))))
        return
    if not args.data or not Path(args.data).is_file():
        raise SystemExit(f"--data precisa apontar para um .jsonl que exista (recebido: {args.data})")
    Path(args.saida).mkdir(parents=True, exist_ok=True)
    if Path("cache/huggingface").is_dir():  # mesmo cache do orn train: não baixa de novo
        os.environ.setdefault("HF_HOME", str(Path("cache/huggingface").resolve()))
    from transformers import AutoTokenizer  # baixa/valida o modelo antes de medir
    from huggingface_hub import snapshot_download
    if not Path(args.model).is_dir():
        snapshot_download(args.model, allow_patterns=["*.json", "*.safetensors", "*.txt"])
    _, n_amostras = carregar_amostras(args.data, AutoTokenizer.from_pretrained(args.model), args.max_len, 1)
    if args.so_threads:
        comparar_threads(args)
        return
    res = buscar(args, n_amostras)
    if args.sustentado > 0:
        sustentar(args, melhor(res[:-1])["cfg"])


if __name__ == "__main__":
    main()
