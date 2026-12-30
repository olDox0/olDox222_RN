# engine/thinking/cot_validator.py
from engine.tools.sandbox_controller import SandboxController

def validate_with_reasoning(code: str, reasoning: str, task: str) -> dict:
    """Valida código usando raciocínio como contexto."""
    
    # 1. Executar no sandbox
    sb = SandboxController()
    result = sb.run(code, timeout=10)
    
    if result.success:
        return {
            "valid": True,
            "code": code,
            "reasoning": reasoning
        }
    
    # 2. Se falhou, reinjetar reasoning + erro no modelo
    correction_prompt = f"""
    [THINK]
    Tarefa original: {task}
    Raciocínio anterior: {reasoning}
    Erro de execução: {result.stderr}
    [/THINK]
    
    Corrija o código abaixo:
    ```python
    {code}
    ```
    """
    
    # 3. Chamar modelo novamente (servidor mantém contexto)
    from engine.tools.server_client import ask
    corrected = ask(correction_prompt, max_tokens=512)
    
    return {
        "valid": False,
        "original_code": code,
        "corrected_output": corrected,
        "error": result.stderr
    }
