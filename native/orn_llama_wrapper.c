// native/orn_llama_wrapper.c
#include "orn_llama_wrapper.h"
#include "llama.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>

// Estado global
static struct llama_model *g_model = NULL;
static struct llama_context *g_ctx = NULL;
static struct llama_sampler *g_smpl = NULL;

// Parâmetros de sampling
static float g_temperature = 0.8f;
static float g_top_p = 0.9f;
static int g_top_k = 40;

// Inicializa o modelo e contexto
ORN_API int orn_init(const char *model_path, int n_ctx, int n_threads) {
    if (g_model != NULL) {
        fprintf(stderr, "[ORN] Modelo já inicializado. Use orn_free() primeiro.\n");
        return -1;
    }

    // Backend init
    llama_backend_init();

    // Carrega modelo
    struct llama_model_params mparams = llama_model_default_params();
    g_model = llama_model_load_from_file(model_path, mparams);
    if (g_model == NULL) {
        fprintf(stderr, "[ORN] Falha ao carregar modelo: %s\n", model_path);
        return -2;
    }

    // Cria contexto
    struct llama_context_params cparams = llama_context_default_params();
    cparams.n_ctx = n_ctx;
    cparams.n_threads = n_threads;
    cparams.n_batch = 512;

    g_ctx = llama_init_from_model(g_model, cparams);
    if (g_ctx == NULL) {
        fprintf(stderr, "[ORN] Falha ao criar contexto\n");
        llama_model_free(g_model);
        g_model = NULL;
        return -3;
    }

    // Cria sampler chain
    struct llama_sampler_chain_params sparams = llama_sampler_chain_default_params();
    g_smpl = llama_sampler_chain_init(sparams);
    
    // Adiciona samplers
    llama_sampler_chain_add(g_smpl, llama_sampler_init_penalties(
        llama_model_n_vocab(g_model),
        64,      // penalty_last_n
        1.1f,    // penalty_repeat
        0.0f,    // penalty_freq
        0.0f     // penalty_present
    ));
    llama_sampler_chain_add(g_smpl, llama_sampler_init_top_k(g_top_k));
    llama_sampler_chain_add(g_smpl, llama_sampler_init_top_p(g_top_p, 1));
    llama_sampler_chain_add(g_smpl, llama_sampler_init_temp(g_temperature));
    llama_sampler_chain_add(g_smpl, llama_sampler_init_dist(1234));

    fprintf(stderr, "[ORN] Modelo carregado: %s (ctx=%d, threads=%d)\n", 
            model_path, n_ctx, n_threads);
    return 0;
}

// Libera recursos
ORN_API void orn_free(void) {
    if (g_smpl != NULL) {
        llama_sampler_free(g_smpl);
        g_smpl = NULL;
    }
    if (g_ctx != NULL) {
        llama_free(g_ctx);
        g_ctx = NULL;
    }
    if (g_model != NULL) {
        llama_model_free(g_model);
        g_model = NULL;
    }
    llama_backend_free();
    fprintf(stderr, "[ORN] Recursos liberados\n");
}

// Hot-reload: libera modelo atual e carrega novo
ORN_API int orn_reload_model(const char *new_model_path, int n_ctx, int n_threads) {
    fprintf(stderr, "[ORN] Hot-reload: %s\n", new_model_path);
    
    // Libera recursos atuais
    orn_free();
    
    // Carrega novo modelo
    return orn_init(new_model_path, n_ctx, n_threads);
}

// Inferência síncrona
ORN_API int orn_infer(const char *prompt, int max_tokens, char *output, int output_size) {
    if (g_ctx == NULL || g_smpl == NULL) {
        fprintf(stderr, "[ORN] Modelo não inicializado\n");
        return -1;
    }

    // Tokeniza prompt
    const int n_prompt_tokens = -llama_tokenize(
        llama_model_get_vocab(g_model),
        prompt, strlen(prompt),
        NULL, 0,
        true, true
    );

    llama_token *prompt_tokens = malloc(n_prompt_tokens * sizeof(llama_token));
    if (prompt_tokens == NULL) {
        return -2;
    }

    int n = llama_tokenize(
        llama_model_get_vocab(g_model),
        prompt, strlen(prompt),
        prompt_tokens, n_prompt_tokens,
        true, true
    );

    if (n < 0) {
        free(prompt_tokens);
        return -3;
    }

    // Cria batch
    struct llama_batch batch = llama_batch_init(n_prompt_tokens, 0, 1);
    for (int i = 0; i < n; i++) {
        llama_batch_add(&batch, prompt_tokens[i], i, {0}, false);
    }
    batch.logits[batch.n_tokens - 1] = true;

    // Processa prompt
    if (llama_decode(g_ctx, batch) != 0) {
        llama_batch_free(batch);
        free(prompt_tokens);
        return -4;
    }

    // Gera tokens
    int n_cur = batch.n_tokens;
    int n_output = 0;
    output[0] = '\0';

    for (int i = 0; i < max_tokens; i++) {
        // Sample próximo token
        llama_token new_token = llama_sampler_sample(g_smpl, g_ctx, -1);

        // Verifica EOS
        if (llama_vocab_is_eog(llama_model_get_vocab(g_model), new_token)) {
            break;
        }

        // Converte token para texto
        char piece[256];
        int n_piece = llama_token_to_piece(
            llama_model_get_vocab(g_model),
            new_token,
            piece, sizeof(piece),
            0, true
        );

        if (n_piece < 0) {
            break;
        }

        // Adiciona ao output
        if (n_output + n_piece < output_size - 1) {
            memcpy(output + n_output, piece, n_piece);
            n_output += n_piece;
            output[n_output] = '\0';
        } else {
            break;
        }

        // Prepara próximo decode
        llama_batch_clear(&batch);
        llama_batch_add(&batch, new_token, n_cur, {0}, true);
        n_cur++;

        if (llama_decode(g_ctx, batch) != 0) {
            break;
        }
    }

    llama_batch_free(batch);
    free(prompt_tokens);

    return n_output;
}

// Inferência com streaming via callback
ORN_API int orn_infer_stream(const char *prompt, int max_tokens, orn_token_callback callback, void *user_data) {
    if (g_ctx == NULL || g_smpl == NULL) {
        fprintf(stderr, "[ORN] Modelo não inicializado\n");
        return -1;
    }

    if (callback == NULL) {
        fprintf(stderr, "[ORN] Callback não fornecido\n");
        return -2;
    }

    // Tokeniza prompt
    const int n_prompt_tokens = -llama_tokenize(
        llama_model_get_vocab(g_model),
        prompt, strlen(prompt),
        NULL, 0,
        true, true
    );

    llama_token *prompt_tokens = malloc(n_prompt_tokens * sizeof(llama_token));
    if (prompt_tokens == NULL) {
        return -3;
    }

    int n = llama_tokenize(
        llama_model_get_vocab(g_model),
        prompt, strlen(prompt),
        prompt_tokens, n_prompt_tokens,
        true, true
    );

    if (n < 0) {
        free(prompt_tokens);
        return -4;
    }

    // Cria batch
    struct llama_batch batch = llama_batch_init(n_prompt_tokens, 0, 1);
    for (int i = 0; i < n; i++) {
        llama_batch_add(&batch, prompt_tokens[i], i, {0}, false);
    }
    batch.logits[batch.n_tokens - 1] = true;

    // Processa prompt
    if (llama_decode(g_ctx, batch) != 0) {
        llama_batch_free(batch);
        free(prompt_tokens);
        return -5;
    }

    // Gera tokens
    int n_cur = batch.n_tokens;
    int n_tokens_generated = 0;

    for (int i = 0; i < max_tokens; i++) {
        // Sample próximo token
        llama_token new_token = llama_sampler_sample(g_smpl, g_ctx, -1);

        // Verifica EOS
        if (llama_vocab_is_eog(llama_model_get_vocab(g_model), new_token)) {
            break;
        }

        // Converte token para texto
        char piece[256];
        int n_piece = llama_token_to_piece(
            llama_model_get_vocab(g_model),
            new_token,
            piece, sizeof(piece),
            0, true
        );

        if (n_piece < 0) {
            break;
        }

        // Chama callback
        int cb_result = callback(piece, n_piece, user_data);
        if (cb_result != 0) {
            // Callback solicitou interrupção
            break;
        }

        n_tokens_generated++;

        // Prepara próximo decode
        llama_batch_clear(&batch);
        llama_batch_add(&batch, new_token, n_cur, {0}, true);
        n_cur++;

        if (llama_decode(g_ctx, batch) != 0) {
            break;
        }
    }

    llama_batch_free(batch);
    free(prompt_tokens);

    return n_tokens_generated;
}
