from pathlib import Path

src = Path("bench_tr03e.py")
dst = Path("bench_tr03f.py")

s = src.read_text(encoding="utf-8")

if dst.exists():
    raise SystemExit("Destino ja existe. Nada foi sobrescrito.")


def replace(old, new):
    global s
    if s.count(old) != 1:
        raise RuntimeError(f"Referencia ambigua ou ausente: {old!r}")
    s = s.replace(old, new, 1)


replace(
    '    p.add_argument("--out", default="tr03_resultado.json")',
    '''    p.add_argument("--profile-steps", type=int, default=1,
                   help="Amostras por epoca e modo; 0 desativa")
    p.add_argument("--out", default="tr03f_resultado.json")'''
)

replace(
    '    torch.set_num_threads(a.threads)',
    '''    if a.profile_steps < 0:
        p.error("profile-steps deve ser >= 0")
    torch.set_num_threads(a.threads)'''
)

replace(
    '        def run(cached):',
    '''        profiles = []

        def profile_step(cached, epoch, index):
            from contextlib import contextmanager

            @contextmanager
            def capture():
                handles = []
                stacks = {}

                def pre_hook(name):
                    def hook(module, args):
                        scope = torch.profiler.record_function(name)
                        scope.__enter__()
                        stacks.setdefault(name, []).append(scope)
                    return hook

                def post_hook(name):
                    def hook(module, args, output):
                        stacks[name].pop().__exit__(None, None, None)
                    return hook

                try:
                    for name, module in model.named_modules():
                        selected = (
                            name.endswith(".self_attn")
                            or name.endswith(".mlp")
                            or name.endswith(".lm_head")
                            or name.endswith(".input_layernorm")
                            or name.endswith(".post_attention_layernorm")
                            or name.endswith(".model.norm")
                        )
                        if selected:
                            handles.append(module.register_forward_pre_hook(
                                pre_hook("module::" + name)))
                            handles.append(module.register_forward_hook(
                                post_hook("module::" + name)))

                    with torch.profiler.profile(
                        activities=[torch.profiler.ProfilerActivity.CPU],
                        record_shapes=False,
                        profile_memory=True,
                        with_stack=False
                    ) as prof:
                        yield

                    events = prof.key_averages()
                    top = sorted(
                        events,
                        key=lambda e: e.self_cpu_time_total,
                        reverse=True
                    )[:40]

                    modules = [
                        e for e in events
                        if e.key.startswith("module::")
                    ]

                    def serialize(e):
                        return {
                            "name": e.key,
                            "calls": e.count,
                            "cpu_total_ms": e.cpu_time_total / 1000,
                            "cpu_self_ms": e.self_cpu_time_total / 1000,
                            "memory_self_bytes": e.self_cpu_memory_usage
                        }

                    profiles.append({
                        "mode": "cached" if cached else "baseline",
                        "epoch": epoch,
                        "index": index,
                        "tokens": len(rows[index]),
                        "top_operations": [serialize(e) for e in top],
                        "modules": [serialize(e) for e in modules]
                    })
                finally:
                    for handle in handles:
                        handle.remove()

            return capture()

        def run(cached):'''
)

replace(
    '''                for i in train:
                    t = time.perf_counter()
                    opt.zero_grad(set_to_none=True)
                    detail = dict(index=i, tokens=len(rows[i]))
                    loss = loss_for(cached, i, detail)
                    t1 = time.perf_counter()
                    loss.backward()
                    t2 = time.perf_counter()
                    opt.step()
                    t3 = time.perf_counter()''',
    '''                from contextlib import nullcontext

                for step_number, i in enumerate(train):
                    instrument = step_number < a.profile_steps
                    scope = (
                        profile_step(cached, epoch + 1, i)
                        if instrument else nullcontext()
                    )
                    t = time.perf_counter()
                    with scope:
                        opt.zero_grad(set_to_none=True)
                        detail = dict(
                            index=i,
                            tokens=len(rows[i]),
                            profiled=instrument
                        )
                        loss = loss_for(cached, i, detail)
                        t1 = time.perf_counter()
                        loss.backward()
                        t2 = time.perf_counter()
                        opt.step()
                        t3 = time.perf_counter()'''
)

replace(
    '"experiment": "TR-03E"',
    '"experiment": "TR-03F"'
)

replace(
    '    Path(a.out).write_text(',
    '''    report["profiles"] = profiles
    report["profiling_note"] = (
        "Tempos incluem overhead do profiler nos passos marcados. "
        "Tempos de modulos sao inclusivos e nao devem ser somados "
        "aos tempos das operacoes. Memoria self e variacao de "
        "alocacoes, nao pico RSS. Prefixo e validacao nao sao "
        "perfilados internamente nesta versao."
    )
    Path(a.out).write_text('''
)

dst.write_text(s, encoding="utf-8")
print(f"CRIADO: {dst}")