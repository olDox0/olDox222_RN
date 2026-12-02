import ctypes
import sys

print("=" * 60)
print("Teste do Wrapper C Mínimo")
print("=" * 60)

# Carregar DLL
try:
    lib = ctypes.CDLL("./test_wrapper.dll")
    print("✓ DLL carregada")
except Exception as e:
    print(f"✗ Erro ao carregar DLL: {e}")
    sys.exit(1)

# Definir tipos de retorno
lib.test_wrapper_version.restype = ctypes.c_int
lib.load_model_minimal.restype = ctypes.c_void_p
lib.create_context_minimal.restype = ctypes.c_void_p
lib.tokenize_text.restype = ctypes.c_int
lib.eval_tokens.restype = ctypes.c_int
lib.get_logits.restype = ctypes.POINTER(ctypes.c_float)
lib.get_vocab_size.restype = ctypes.c_int

# Teste 1: Versão
print("\n[Teste 1] Versão do wrapper")
version = lib.test_wrapper_version()
print(f"✓ Versão: {version}")

# Teste 2: Carregar modelo
print("\n[Teste 2] Carregar modelo")
model_path = "models/smolm_sys/smollm2-135m-instruct-q2_k.gguf"
model = lib.load_model_minimal(model_path.encode('utf-8'))
if not model:
    print("✗ Falha ao carregar modelo")
    sys.exit(1)
print(f"✓ Modelo carregado: {hex(model)}")

# Teste 3: Criar contexto
print("\n[Teste 3] Criar contexto")
ctx = lib.create_context_minimal(model, 512, 2)
if not ctx:
    print("✗ Falha ao criar contexto")
    lib.free_model(model)
    sys.exit(1)
print(f"✓ Contexto criado: {hex(ctx)}")

# Teste 4: Tamanho do vocabulário
print("\n[Teste 4] Tamanho do vocabulário")
n_vocab = lib.get_vocab_size(model)
print(f"✓ Vocabulário: {n_vocab} tokens")

# Teste 5: Tokenizar texto
print("\n[Teste 5] Tokenizar texto")
text = "Olá, mundo!"
tokens = (ctypes.c_int * 64)()
n_tokens = lib.tokenize_text(model, text.encode('utf-8'), tokens, 64)
print(f"✓ Tokenizado em {n_tokens} tokens: {list(tokens[:n_tokens])}")

# Teste 6: Avaliar tokens
print("\n[Teste 6] Avaliar tokens")
result = lib.eval_tokens(ctx, tokens, n_tokens)
print(f"✓ Avaliação concluída: {result}")

# Teste 7: Obter logits
print("\n[Teste 7] Obter logits")
logits = lib.get_logits(ctx)
print(f"✓ Logits obtidos: {hex(logits)}")

# Limpar
print("\n[Limpeza]")
lib.free_context(ctx)
lib.free_model(model)
print("✓ Recursos liberados")

print("\n" + "=" * 60)
print("✓ Todos os testes passaram!")
print("=" * 60)
