// llama_wrapper.c - Wrapper minimalista para llama.cpp
// Compilação: gcc -shared -o llama_wrapper.dll -O2 llama_wrapper.c -Illama.cpp/include -Lllama.cpp/build/bin -lllama

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// Incluir headers do llama.cpp
#include "llama.h"

// Estruturas globais para manter estado
static struct llama_model *g_model = NULL;
static struct llama_context *g_ctx = NULL;
static struct llama_vocab *g_vocab = NULL;

// Inicializar o modelo e contexto
int wrapper_init(const char *model_path, int n_ctx, int n_threads) {
    // Inicializar backend
    ggml_backend_load_all();
    llama_backend_init();

    // Parâmetros do modelo
    struct llama_model_params model_params = llama_model_default_params();
    model_params.n_gpu_layers = 0;  // CPU only

    // Carregar modelo
    g_model = llama_model_load_from_file(model_path, model_params);
    if (!g_model) {
        fprintf(stderr, "Erro ao carregar modelo: %s\n", model_path);
        return -1;
    }

    // Parâmetros do contexto
    struct llama_context_params ctx_params = llama_context_default_params();
    ctx_params.n_ctx = n_ctx;
    ctx_params.n_threads = n_threads;

    // Criar contexto
    g_ctx = llama_init_from_model(g_model, ctx_params);
    if (!g_ctx) {
        fprintf(stderr, "Erro ao criar contexto\n");
        llama_free_model(g_model);
        g_model = NULL;
        return -1;
    }

    // Obter vocabulário
    g_vocab = llama_model_get_vocab(g_model);

    return 0;
}

// Limpar recursos
void wrapper_free() {
    if (g_ctx) {
        llama_free(g_ctx);
        g_ctx = NULL;
    }
    if (g_model) {
        llama_free_model(g_model);
        g_model = NULL;
    }
    llama_backend_free();
    g_vocab = NULL;
}

// Tokenizar texto
int wrapper_tokenize(const char *text, int *tokens, int max_tokens, int add_bos) {
    if (!g_vocab) return -1;

    int n_tokens = llama_tokenize(
        g_vocab,
        text,
        strlen(text),
        tokens,
        max_tokens,
        add_bos,
        false  // parse_special
    );

    return n_tokens;
}

// Detokenizar para texto
int wrapper_detokenize(const int *tokens, int n_tokens, char *text, int max_text_len) {
    if (!g_vocab) return -1;

    int n_chars = llama_detokenize(
        g_vocab,
        tokens,
        n_tokens,
        text,
        max_text_len,
        false,  // remove_special
        false   // unparse_special
    );

    return n_chars;
}

// Decodificar tokens (fazer forward pass)
int wrapper_decode(const int *tokens, int n_tokens) {
    if (!g_ctx) return -1;

    // Criar batch
    struct llama_batch batch = {
        .n_tokens = n_tokens,
        .token = (llama_token *)tokens,
        .pos = NULL,  // Usar posições sequenciais
        .n_seq_id = NULL,
        .seq_id = NULL,
        .logits = NULL,
        .embd = NULL
    };

    // Decodificar
    int result = llama_decode(g_ctx, batch);
    return result;
}

// Amostrar próximo token (greedy)
int wrapper_sample_greedy(int n_vocab) {
    if (!g_ctx) return -1;

    // Obter logits do último token
    float *logits = llama_get_logits(g_ctx);
    if (!logits) return -1;

    // Encontrar token com maior probabilidade
    int best_token = 0;
    float best_logit = logits[0];

    for (int i = 1; i < n_vocab; i++) {
        if (logits[i] > best_logit) {
            best_logit = logits[i];
            best_token = i;
        }
    }

    return best_token;
}

// Gerar texto completo
int wrapper_generate(const char *prompt, char *output, int max_output_len, int max_tokens) {
    if (!g_ctx || !g_vocab) return -1;

    int n_vocab = llama_n_vocab(g_vocab);

    // Tokenizar prompt
    int *prompt_tokens = (int *)malloc(max_tokens * sizeof(int));
    if (!prompt_tokens) return -1;

    int n_prompt = wrapper_tokenize(prompt, prompt_tokens, max_tokens, 1);
    if (n_prompt < 0) {
        free(prompt_tokens);
        return -1;
    }

    // Decodificar prompt
    if (wrapper_decode(prompt_tokens, n_prompt) != 0) {
        free(prompt_tokens);
        return -1;
    }

    // Gerar tokens
    int *gen_tokens = (int *)malloc(max_tokens * sizeof(int));
    if (!gen_tokens) {
        free(prompt_tokens);
        return -1;
    }

    int n_gen = 0;
    int current_token = wrapper_sample_greedy(n_vocab);

    while (n_gen < max_tokens - 1) {
        gen_tokens[n_gen++] = current_token;

        // Verificar EOS
        if (llama_token_is_eog(g_vocab, current_token)) {
            break;
        }

        // Decodificar token atual
        if (wrapper_decode(&current_token, 1) != 0) {
            break;
        }

        // Amostrar próximo token
        current_token = wrapper_sample_greedy(n_vocab);
    }

    // Detokenizar
    int n_chars = wrapper_detokenize(gen_tokens, n_gen, output, max_output_len);

    free(prompt_tokens);
    free(gen_tokens);

    return n_chars;
}

// Obter tamanho do vocabulário
int wrapper_get_vocab_size() {
    if (!g_vocab) return 0;
    return llama_n_vocab(g_vocab);
}
