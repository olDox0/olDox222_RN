# ORN: treino rápido e ciclo think com sandbox

Registro de 31/12/2026 e 01/01/2027, branch `training_research`.
Máquina: Bluebaby (i5, 12 processadores lógicos), treino só em CPU.

## Objetivo

O treino é o maior gargalo do ORN: o notebook não aguenta muito tempo ligado.
A ideia é ter modelos especialistas treinados em pouco tempo e ligados ao resto do sistema.

Visão de longo prazo: o modelo prototipar bases de sistemas, criar arquivos e pastas no
sandbox e elaborar sistemas complexos, corrigindo-se pelo retorno do sandbox.

## Onde estamos

| Peça | Estado |
|---|---|
| Merge LoRA para GGUF | corrigido, com testes |
| Treino curto (4 camadas com cache) | funciona: 10,5 min |
| Modelo usa `[THINK]` e para sozinho | sim, em 3 de 3 perguntas |
| Ciclo think + sandbox | aprovou 2 pedidos simples na 1ª rodada |
| Volta do erro ao modelo com o modelo real | **ainda não exercitada** |
| Qualidade do raciocínio | fraca: aprendeu o formato, não o conteúdo |

## Ferramentas (na raiz do ORN)

| Arquivo | Para que serve |
|---|---|
| `tuner_treino.py` | mede o tempo por passo em várias configurações (`--so-threads`, `--sustentado MIN`) |
| `treino_rapido.py` | treino nas últimas N camadas, com cache das congeladas |
| `comparar_modelos.py` | diz quais pesos mudaram entre dois `.gguf` |
| `ver_parada.py` | diz se o modelo para sozinho e se usa os marcadores |
| `ciclo_think.py` | gera, roda o self-test no sandbox e devolve o erro |

## Como repetir

```bat
python treino_rapido.py --data data\processed\qwen_cot_v2\train.jsonl --model Qwen/Qwen2.5-Coder-0.5B-Instruct --samples 0 --epochs 1 --last-layers 4 --max-len 512 --lr 2e-4 --out data\training\marcador_v2
orn models merge marcador_v2 --base models\sicdox\qwen2.5-coder-0.5b-instruct-fp16.gguf --out models\sicdox\marcador-v2.gguf
python ver_parada.py models\sicdox\marcador-v2.gguf treino
python ciclo_think.py "Crie uma função fatorial recursiva" --teste "assert fatorial(5) == 120"
```

## Erro encontrado no merge

- O `merge.py` transpunha a correção nas matrizes quadradas (`q_proj` e `o_proj`).
- Com base quantizado (`q2_k`), nada era fundido e o comando dizia "sucesso".
- Modelos fundidos antes da correção podem ter sido prejudicados. Quem ainda tem o adapter
  pode refazer o merge, sem treinar de novo.

## Medições de treino

Qwen2.5-Coder-0.5B, 108 linhas de dataset.

| Treino | Configuração | Tempo total | Resultado |
|---|---|---|---|
| `qwen_cot_v2` (antigo) | 3 épocas, batch 4 | não medido | pesos mudaram 0,07%; respostas iguais às do base |
| `marcador_v1` | modelo todo, 1 época, lr 2e-4 | 27 min (12 s/passo) | pesos mudaram 2,45% |
| `marcador_v2` | 4 camadas com cache, 1 época, lr 2e-4 | 10,5 min (3,3 s/passo) | usa `[THINK]`, para sozinho |

O `marcador_v1` usou `max-length 384` e teve 22 amostras cortadas. Use 512.

### Tuner (segunda rodada, s/passo)

| Configuração | s/passo | RAM |
|---|---|---|
| padrão do torch, modelo todo | 13,39 | 4,5 GB |
| 2 threads nos processadores 0 e 2 | 13,72 | 4,5 GB |
| 2 threads nos processadores 0 e 1 | 20,57 | 4,5 GB |
| loss só na resposta | 12,90 | 4,0 GB |
| últimas 8 camadas, com cache | 4,66 | 3,3 GB |
| últimas 4 camadas, com cache | 4,29 | 3,3 GB |

- Não prender em 0 e 1: pelos tempos, são o mesmo núcleo.
- As configurações rápidas variam entre rodadas (4 camadas com cache: 3,08 e 4,29).
- O cache custa de 3 a 5 s por amostra, uma vez.
- Orçamento de 10 min: cerca de 75 a 90 amostras com 1 época.

## Ciclo think

```
pergunta -> [THINK] + código -> revisor exige assert -> sandbox roda
                 ^                                          |
                 +------------ erro (até 3 rodadas) --------+
```

- Sandbox padrão: Alpine no QEMU. Se ele não funcionar, nada é aprovado.
- `--sandbox windows` limita tempo e memória, mas não isola arquivos nem rede.
- Cada rodada é gravada em `data\ciclo_think.jsonl`.
- Limite: código e teste errados do mesmo jeito passam. Use `--teste` quando souber o esperado.

## Pendências conhecidas

- `data\processed\qwen_cot_v2` tem 54 amostras distintas repetidas duas vezes.
- A validação Python do `engine\thinking\code_hook.py` responde "ok" com o QEMU desligado.
- `orn train` ainda não usa as otimizações do `treino_rapido.py`.
- `ciclo_think.py` trabalha com um único arquivo; não cria pastas nem projetos.

## Próximos passos

1. Rodar o ciclo com pedidos mais difíceis, até o modelo errar, e ver se ele corrige.
2. Montar um conjunto fixo de tarefas para medir quantas passam, antes e depois de cada treino.
3. Tirar as repetições do dataset.
4. Treinar com pares "erro do sandbox, correção" tirados do log.
5. Levar o treino rápido para o `orn train`.
6. Especialistas: Python básico com diff unificado (patches) e problemas Python com sandbox.
7. Sandbox com vários arquivos e pastas.
