# docs/planning/moe\_caseiro.md

\# ORN — MoE Caseiro (Mixture of Experts Local)



\## 1. Conceito

Em vez de depender de um único modelo grande (lento) ou um modelo pequeno generalista (alucinador), o ORN atua como um \*\*Roteador Inteligente\*\* que despacha a tarefa para \*\*Especialistas LoRA/GGUF\*\* treinados para tarefas específicas.



\## 2. Arquitetura Proposta

\- \*\*Roteador (Qwen 0.5B):\*\* 

&#x20; - Analisa o `intent` do usuário (ex: "diff", "python\_basico", "refatorar").

&#x20; - Decide qual especialista chamar.

&#x20; - Valida a saída do especialista via AST/Sandbox.

\- \*\*Especialista A (`smollm2-135m-diff-final`):\*\* 

&#x20; - Tarefa: Gerar patches no formato `@N \\n - \\n +`.

&#x20; - Vantagem: Altíssima taxa de sucesso no formato, baixo custo computacional.

\- \*\*Especialista B (`smollm2-135m-python-v1`):\*\* 

&#x20; - Tarefa: Garantir sintaxe Python válida, type hints e estruturas básicas.

\- \*\*Especialista C (Generalista Fallback):\*\* 

&#x20; - Tarefa: Responder perguntas conceituais ou tarefas complexas que exigem contexto longo.



\## 3. Fluxo de Execução (`orn diff`)

1\. Usuário executa `orn diff arquivo.py -i "..."`.

2\. Roteador (Qwen) classifica: `intent = "diff\_strict"`.

3\. Roteador injeta `--model smollm2-135m-diff-final` na chamada de inferência.

4\. Especialista gera o patch.

5\. \*\*Guard AST:\*\* Verifica nomes indefinidos, loops infinitos.

6\. \*\*Guard Sandbox:\*\* Executa o código (se aplicável).

7\. Se falhar: Roteador pede correção ao Especialista B (Python) ou fallback para Generalista.



\## 4. Próximos Passos (Implementação)

\- \[ ] Mapear todos os modelos `.gguf` treinados no diretório `models/smolm\_sys/`.

\- \[ ] Criar um comando `orn route <instrução>` que apenas classifique a intenção e sugira o modelo.

\- \[ ] Modificar `generate\_and\_apply()` para aceitar `model\_alias` dinâmico baseado na tarefa.

\- \[ ] Testar o pipeline: Roteador -> Especialista Diff -> AST Guard.

