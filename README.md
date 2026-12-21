# ORN — olDox222 Rede Neural

ORN é uma Interface de Linha de Comando de Inteligência Artificial (AI CLI) desenvolvida do zero para operar como um assistente de código local, rodando sobre hardware com **alta restrição de recursos**. 

Projetado especificamente para rodar o modelo **Qwen2.5-Coder-0.5B-Instruct (GGUF)** de forma viável em processadores legados de baixa potência (ex: **Intel Celeron N2808**, 2 threads, sem AVX).

## 🚀 Funcionalidades

* **Iniciativa Llama-cpp Otimizada:** Pipeline de compilação C/C++ personalizado desativando instruções modernas não suportadas e forçando compilação `SSE4.1/SSE4.2`.
* **Vulcan Optimizer (`doxoade vulcan`):** Um compilador/otimizador proprietário integrado que varre dependências do Python (como o *binding* do `llama_cpp`), remove docstrings, minifica variáveis e converte código `.py` em binários `.pyd` compilados com SIMD, economizando memória RAM e ciclos de CPU.
* **ORN Brain:** Sistema telemétrico interno que monitora o uso de tokens, tempos de predição, cargas de CPU, RAM e histórico de rascunhos (*drafts*).
* **Gestão de Contexto Agressiva:** Buffer contínuo de 384 tokens e métricas precisas desenhadas para não estourar a RAM limitada do sistema.

## 🛠️ Requisitos de Sistema

* **OS:** Windows
* **CPU:** Intel Celeron N2808 (Arquitetura Silvermont) ou superior.
* **RAM:** Uso estimado de 430MB a 450MB em tempo de inferência.
* **Python:** 3.10+ (Homologado em 3.12.4).
* **Compilador:** `w64devkit` (GCC/G++) acessível no PATH para compilações locais.

## Instalação

### Windows — ambiente de desenvolvimento

No diretório do repositório:

```cmd
python -m venv venv
.\venv\Scripts\activate
python -m pip install -e .
orn --help
orn config --show
```

A instalação base disponibiliza a CLI; não instala o modelo GGUF nem o backend de inferência. Para recursos opcionais, instale apenas os grupos necessários:

```cmd
python -m pip install -e ".[telemetry,vector]"
```

Grupos declarados: `inference` (llama-cpp-python), `telemetry` (psutil), `vector` (numpy), `web` (Beautiful Soup), `build-tools` (Cython) e `dev` (pytest). Os grupos não garantem compatibilidade de ABI ou ISA. Instalar `inference` pode iniciar uma compilação local se não houver wheel compatível. Verifique o artefato antes de instalar, especialmente em CPUs sem AVX.

O `requirements.txt` é uma lista legada do ambiente de desenvolvimento, não o instalador mínimo. Inclui PyTorch; não o instale automaticamente para executar a CLI básica.

O `install.py` é o instalador legado de build para Windows. O comando abaixo solicita recompilação e altera o ambiente; requer compilador e ferramentas de build compatíveis:

```cmd
python install.py --recompile
```

Para verificar o ambiente pelo instalador legado:

```cmd
python install.py --check
```

### Linux e Alpine

A CLI Python pode ser instalada em um venv com `python -m pip install -e .`. O provisionamento do backend nativo é específico da plataforma; Alpine/musl e Linux/glibc não são intercambiáveis. Não execute o build Windows de `install.py` nessas plataformas. A homologação de instalação limpa e atualização permanece pendente.

### Recuperação

Se a CLI não estiver disponível, ative o venv e execute `python -m pip install -e .` na raiz. Para conferir dependências instaladas, execute `python -m pip check`. Para problemas de backend, confirme a compatibilidade da wheel com a versão Python, arquitetura e ISA antes de reinstalar. Preserve modelos e configurações ao recriar o venv.

## 🧠 Uso (CLI)

Pergunte diretamente à Rede Neural através do comando `think`:

```cmd
orn think "faça buffer python" --raw --telemetry
```

Para inspecionar a velocidade de processamento, telemetria em tempo real e uso de RAM, acesse o painel *brain*:
```cmd
orn brain --json-output -n 2
```

Saiba mais em:
```cmd
orn --help
orn tutorial
```

---


## 🧩 Preset para pouca RAM (perfil low-memory)

Para máquinas com RAM muito limitada, ative o perfil de memória reduzida no bridge:

```cmd
set ORN_MEMORY_PROFILE=low
orn config --show
```

O perfil `low` aplica defaults mais conservadores (ex.: `use_mlock=False`, `n_batch` menor, `active_window` menor e `ttl_seconds` mais curto), reduzindo pressão de memória e descarregando o modelo mais cedo em ociosidade.

Se necessário, você ainda pode sobrescrever qualquer flag por variável de ambiente existente (`ORN_USE_MMAP`, `ORN_NO_ALLOC`, `ORN_ACTIVE_WINDOW`, etc.).

---
2026.12.21 
