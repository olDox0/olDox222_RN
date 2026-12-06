#ifndef ORN_LLAMA_WRAPPER_H
#define ORN_LLAMA_WRAPPER_H

#ifdef _WIN32
  #define ORN_API __declspec(dllexport)
#else
  #define ORN_API
#endif

/* Troca de modelo em runtime (hot-reload).
 * Libera o modelo atual e carrega um novo.
 * KV cache e história são perdidos (aceitável para A/B testing). */
ORN_API int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads);

#ifdef __cplusplus
extern "C" {
#endif

ORN_API int orn_test_single_decode(const char* text);

ORN_API int orn_init(const char* model_path, int n_ctx, int n_threads);

ORN_API int orn_infer(
    const char* prompt,
    int max_tokens,
    char* output,
    int output_size
);

/* Callback chamado a cada peça de token gerada.
   Retorne 0 para continuar, qualquer outro valor para interromper. */
typedef int (*orn_token_cb)(const char* piece, int n_bytes, void* user_data);

int orn_reload_model(const char* new_model_path, int n_ctx, int n_threads)
{
    if (!new_model_path || !new_model_path[0]) return -10;

    /* 1. Libera recursos atuais (se houver) */
    if (g_ready) {
        orn_free();
    }

    /* 2. Recarrega com novos parâmetros */
    return orn_init(new_model_path, n_ctx, n_threads);
}

ORN_API int orn_infer_stream(
    const char*    prompt,
    int            max_tokens,
    orn_token_cb   callback,
    void*          user_data
);

ORN_API void orn_free(void);

/* ────────────────────────────────────────────────────────────────────
 * M5.1 — KV Cache Persistence (2026-12-02)
 * Ver blitz_numpyless_research.md § M5.1 para o contrato completo.
 * ABI: header 64 bytes, little-endian (Windows x86-64).
 * ──────────────────────────────────────────────────────────────────── */

/* Retorna o llama_context* ativo. NULL se não inicializado. */
ORN_API void* orn_get_ctx(void);

/* Serializa KV cache + estado do contexto em arquivo binário.
 * model_hash_16: primeiros 16 bytes de SHA256(model.gguf).
 * Retorna 0 em sucesso; <0 em erro (ver ORN_ERR_* no .c). */
ORN_API int orn_save_kv(const char* path, const void* model_hash_16);

/* Carrega KV cache de arquivo binário. Valida magic → version →
 * model_hash → n_ctx → crc32 → aplica (via llama_state_set_data).
 * Retorna 0 em sucesso; <0 em erro. */
ORN_API int orn_load_kv(const char* path, const void* model_hash_16);

/* Info do KV. Qualquer out_* pode ser NULL. */
ORN_API int orn_kv_info(int* out_ctx_size,
                        unsigned long long* out_state_size,
                        void* out_model_hash_16);

#ifdef __cplusplus
}
#endif

#endif
