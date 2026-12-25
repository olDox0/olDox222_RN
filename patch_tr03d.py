from pathlib import Path

path = Path("bench_tr03d.py")
src = path.read_text(encoding="utf-8-sig")

def replace(old, new):
    global src
    if src.count(old) != 1:
        raise RuntimeError(f"Trecho inesperado: {old[:80]}")
    src = src.replace(old, new, 1)

# Controle da ordem experimental
replace(
    '    p.add_argument("--out",',
    '''    p.add_argument("--order", choices=["baseline", "cached"],
                   default="baseline")
    p.add_argument("--out",'''
)

# Separar tempo de treinamento e validacao
replace(
    '                losses, times = [], []',
    '''                losses, times = [], []
                epoch_start = time.perf_counter()'''
)

replace(
    '''                history.append({"epoch": epoch + 1, "train_loss": statistics.mean(losses),
                                "step_s": times, "val_loss": validate(cached)})''',
    '''                train_s = time.perf_counter() - epoch_start
                val_start = time.perf_counter()
                val_loss = validate(cached)
                val_s = time.perf_counter() - val_start
                history.append({
                    "epoch": epoch + 1,
                    "train_loss": statistics.mean(losses),
                    "train_s": train_s,
                    "step_s": times,
                    "val_loss": val_loss,
                    "val_s": val_s
                })'''
)

# Permitir alternancia da ordem
replace(
    '''        baseline, bp = run(False)
        cached, cp = run(True)''',
    '''        if a.order == "cached":
            cached, cp = run(True)
            baseline, bp = run(False)
        else:
            baseline, bp = run(False)
            cached, cp = run(True)'''
)

replace(
    '"experiment": "TR-03",',
    '"experiment": "TR-03D",'
)

path.write_text(src, encoding="utf-8")
print("TR-03D instrumentado com sucesso.")