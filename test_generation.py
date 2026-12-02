import ctypes
import sys
from pathlib import Path

# Configurar caminhos
WRAPPER_PATH = Path("llama_wrapper.dll")
MODEL_PATH = Path("models/smolm_sys/smollm2-135m-instruct-q2_k.gguf")

# Verificar se arquivos existem
if not WRAPPER_PATH.exists():
    print(f"Erro: {WRAPPER_PATH} não encontrado")
    print("Compile o wrapper primeiro: gcc -shared -o llama_wrapper.dll llama_wrapper.c -L/path/to/llama.cpp -lllama")
    sys.exit(1)

if not MODEL_PATH.exists():
    print(f"Erro: {MODEL_PATH} não encontrado")
    sys.exit(1)

# Carregar biblioteca
lib = ctypes.CDLL(str(WRAPPER_PATH))

# Definir tipos de retorno e argumentos
lib.load_model.restype = ctypes.c_void_p
lib.load_model.argtypes = [ctypes.c_char_p]

lib.create_context.restype = ctypes.c_void_p
lib.create_context.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]

lib.free_context.restype = None
lib.free_context.argtypes = [ctypes.c_void_p]

lib.free_model.restype = None
lib.free_model.argtypes = [ctypes.c_void_p]

lib.generate_text.restype = ctypes.c_int
lib.generate_text.argtypes = [
    ctypes.c_void_p,  # ctx
    ctypes.c_void_p,  # model
    ctypes.c_char_p,  # prompt
    ctypes.c_char_p,  # output_text
    ctypes.c_int,     # max_output_length
    ctypes.c_int,     # max_tokens_to_generate
    ctypes.POINTER(ctypes.c_int)  # tokens_generated_out
]

def main():
    print("=" * 80)
    print("ORN - Sistema de IA com llama.cpp nativo")
    print("=" * 80)
    print()
    
    # 1. Carregar modelo
    print("Carregando modelo...")
    model = lib.load_model(str(MODEL_PATH).encode('utf-8'))
    if not model:
        print("Erro ao carregar modelo")
        sys.exit(1)
    print(f"Modelo carregado: {hex(model)}")
    print()
    
    # 2. Criar contexto
    print("Criando contexto de inferência...")
    n_ctx = 512       # Tamanho do contexto
    n_threads = 2     # Threads para CPU
    ctx = lib.create_context(model, n_ctx, n_threads)
    if not ctx:
        print("Erro ao criar contexto")
        lib.free_model(model)
        sys.exit(1)
    print(f"Contexto criado: {hex(ctx)}")
    print()
    
    # 3. Gerar texto
    prompt = "Olá, como você está?"
    print(f"Prompt: {prompt}")
    print()
    
    max_output_length = 1024
    max_tokens = 50
    output_buffer = ctypes.create_string_buffer(max_output_length)
    tokens_generated = ctypes.c_int(0)
    
    print("Gerando texto...")
    print("-" * 80)
    
    result = lib.generate_text(
        ctx,
        model,
        prompt.encode('utf-8'),
        output_buffer,
        max_output_length,
        max_tokens,
        ctypes.byref(tokens_generated)
    )
    
    print("-" * 80)
    print()
    
    if result == 0:
        generated_text = output_buffer.value.decode('utf-8', errors='replace')
        print(f"Texto gerado ({tokens_generated.value} tokens):")
        print(f"{prompt}{generated_text}")
        print()
        print("✅ Milestone 2 concluído com sucesso!")
    else:
        print(f"❌ Erro na geração: {result}")
    
    # 4. Limpar recursos
    print()
    print("Liberando recursos...")
    lib.free_context(ctx)
    lib.free_model(model)
    print("Recursos liberados")
    print()
    print("=" * 80)

if __name__ == "__main__":
    main()
