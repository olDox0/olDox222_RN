#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "llama.h"

#ifdef _WIN32
    #define EXPORT __declspec(dllexport)
#else
    #define EXPORT __attribute__((visibility("default")))
#endif

// Estado global
static struct llama_model* g_model = NULL;
static struct llama_context* g_ctx = NULL;
static struct llama_sampler* g_sampler = NULL;

EXPORT int wrapper_init(const char* model_path) {
    // Inicializar backend
    ggml_backend_load_all();
    llama_backend_init();
    
    // Parâmetros do modelo
    struct llama_model_params model_params = llama_model_default_params();
    model_params.n_gpu_layers = 0;
    
    // Carregar modelo
    g_model = llama_model_load_from_file(model_path, model_params);
    if (!g_model) {
        fprintf(stderr, "Failed to load model\n");
        return -1;
    }
    
    // Parâmetros do contexto
    struct llama_context_params ctx_params = llama_context_default_params();
    ctx_params.n_ctx = 512;
    ctx_params.n_threads = 2;
    ctx_params.n_batch = 32;
    
    // Criar contexto
    g_ctx = llama_init_from_model(g_model, ctx_params);
    if (!g_ctx) {
        fprintf(stderr, "Failed to create context\n");
        llama_model_free(g_model);
        g_model = NULL;
        return -2;
    }
    
    // Criar sampler
    g_sampler = llama_sampler_init_greedy();
    
    return 0;
}

EXPORT int wrapper_tokenize(const char* text, int* tokens, int max_tokens) {
    if (!g_model) return -1;
    
    const struct llama_vocab* vocab = llama_model_get_vocab(g_model);
    
    int n_tokens = llama_tokenize(
        vocab,
        text,
        strlen(text),
        (llama_token*)tokens,
        max_tokens,
        true,
        false
    );
    
    return n_tokens;
}

EXPORT int wrapper_decode_prompt(const int* tokens, int n_tokens) {
    if (!g_ctx) return -1;
    
    // Usar llama_batch_get_one (API helper que cria batch corretamente)
    struct llama_batch batch = llama_batch_get_one((llama_token*)tokens, n_tokens);
    
    int result = llama_decode(g_ctx, batch);
    
    // Liberar batch
    llama_batch_free(batch);
    
    return result;
}

EXPORT int wrapper_decode_token(int token, int pos) {
    if (!g_ctx) return -1;
    
    // Usar llama_batch_get_one para token único
    llama_token t = (llama_token)token;
    struct llama_batch batch = llama_batch_get_one(&t, 1);
    
    // Ajustar posição manualmente (batch_get_one assume pos=0)
    if (batch.pos) {
        batch.pos[0] = (llama_pos)pos;
    }
    
    int result = llama_decode(g_ctx, batch);
    
    // Liberar batch
    llama_batch_free(batch);
    
    return result;
}

EXPORT int wrapper_sample_greedy(void) {
    if (!g_ctx || !g_sampler) return -1;
    
    return llama_sampler_sample(g_sampler, g_ctx, -1);
}

EXPORT int wrapper_token_to_piece(int token, char* buf, int buf_size) {
    if (!g_model) return -1;
    
    const struct llama_vocab* vocab = llama_model_get_vocab(g_model);
    
    int n = llama_token_to_piece(
        vocab,
        (llama_token)token,
        buf,
        buf_size,
        0,
        false
    );
    
    return n;
}

EXPORT int wrapper_get_vocab_size(void) {
    if (!g_model) return -1;
    
    const struct llama_vocab* vocab = llama_model_get_vocab(g_model);
    return llama_vocab_n_tokens(vocab);
}

EXPORT void wrapper_free(void) {
    if (g_sampler) {
        llama_sampler_free(g_sampler);
        g_sampler = NULL;
    }
    if (g_ctx) {
        llama_free(g_ctx);
        g_ctx = NULL;
    }
    if (g_model) {
        llama_model_free(g_model);
        g_model = NULL;
    }
    llama_backend_free();
}
