# engine/thinking/cot_parser.py
import re

def parse_cot_output(output: str) -> dict:
    """Extrai raciocínio e código do output CoT."""
    
    # Extrair raciocínio
    think_match = re.search(
        r'\[THINK\](.*?)\[/THINK\]',
        output,
        re.DOTALL | re.IGNORECASE
    )
    reasoning = think_match.group(1).strip() if think_match else ""
    
    # Extrair código
    code_match = re.search(
        r'```python\s*\n(.*?)```',
        output,
        re.DOTALL
    )
    code = code_match.group(1).strip() if code_match else ""
    
    return {
        "reasoning": reasoning,
        "code": code,
        "has_reasoning": bool(reasoning),
        "has_code": bool(code)
    }
