def potencia(base: float, exp: int) -> float:
    """Calcula a base elevada à expoente."""
    
    if not isinstance(exp, (int, float)):
        raise TypeError("Exp deve ser um número inteiro ou ponto flutuante.")
        
    return base ** exp
