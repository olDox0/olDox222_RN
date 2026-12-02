// llama_wrapper.c - Wrapper moderno para llama.cpp (API 2024+)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "llama.h"

typedef struct {
    struct llama_model *model;
    struct llama_context *ctx;
    const struct llama_vocab *vocab;
    struct llama_sampler *sampler;
} LlamaState;

__declspec(dllexport) LlamaState* llama_init(const char *model_path, int n_ctx, int n_threads) {
    LlamaState *state = (LlamaState*)calloc(1, sizeof(LlamaState));
    if (!state) return NULL;

    // Carregar modelo
    struct llama_model_params model_params = llama_model_default_params();
    model_params.n_gpu_layers = 0;
    
    state->model = llama_model_load_from_file(model_path, model_params);
    if (!state->model) {
        fprintf(stderr, "Erro: falha ao carregar modelo %s\n", model_path);
        free(state);
        return NULL;
    }

    // Obter vocabulário (API moderna)
    state->vocab = llama_model_get_vocab(state->model);
    if (!state->vocab) {
        fprintf(stderr, "Erro: falha ao obter vocabulário\n");
        llama_model_free(state->model);
        free(state);
        return NULL;
    }

    // Criar contexto
    struct llama_context_params ctx_params = llama_context_default_params();
    ctx_params.n_ctx = n_ctx;
    ctx_params.n_threads = n_threads;
    ctx_params.n_threads_batch = n_threads;
    ctx_params.n_batch = 512;
    
    state->ctx = llama_init_from_model(state->model, ctx_params);
    if (!state->ctx) {
        fprintf(stderr, "Erro: falha ao criar contexto\n");
        llama_model_free(state->model);
        free(state);
        return NULL;
    }

    // Criar sampler greedy
    state->sampler = llama_sampler_init_greedy();
    if (!state->sampler) {
        fprintf(stderr, "Erro: falha ao criar sampler\n");
        llama_free(state->ctx);
        llama_model_free(state->model);
        free(state);
        return NULL;
    }

    return state;
}

__declspec(dllexport) int llama_generate(LlamaState *state, const char *prompt, char *output, int max_output_len, int max_tokens) {
    if (!state || !state->ctx || !state->vocab || !prompt || !output) {
        fprintf(stderr, "Erro: parâmetros inválidos\n");
        return -1;
    }

    output[0] = '\0';

    // Tokenizar o prompt usando API moderna (vocab, não model)
    int max_prompt_tokens = 1024;
    llama_token *tokens = (llama_token*)malloc(max_prompt_tokens * sizeof(llama_token));
    if (!tokens) return -2;

    int n_prompt = llama_tokenize(
        state->vocab,  // API moderna: usa vocab
        prompt,
        strlen(prompt),
        tokens,
        max_prompt_tokens,
        true,   // add_special
        false   // parse_special
    );

    if (n_prompt < 0) {
        fprintf(stderr, "Erro: falha na tokenização (n_prompt=%d)\n", n_prompt);
        free(tokens);
        return -3;
    }

    // Processar o prompt em lotes
    for (int i = 0; i < n_prompt; i += 32) {
        int batch_size = (i + 32 < n_prompt) ? 32 : (n_prompt - i);
        
        // Usar llama_batch_get_one para criar batch simples
        struct llama_batch batch = llama_batch_get_one(&tokens[i], batch_size);
        
        // Ajustar posição e logits
        for (int j = 0; j < batch_size; j++) {
            batch.pos[j] = i + j;
            batch.logits[j] = (i + j == n_prompt - 1) ? 1 : 0;
        }

        int result = llama_decode(state->ctx, batch);
        if (result != 0) {
            fprintf(stderr, "Erro: falha no decode do prompt (batch %d, result=%d)\n", i, result);
            free(tokens);
            return -4;
        }
    }

    free(tokens);

    // Gerar tokens
    int n_generated = 0;
    int current_pos = n_prompt;
    int out_pos = 0;

    for (int i = 0; i < max_tokens; i++) {
        // Samplear próximo token
        llama_token new_token = llama_sampler_sample(state->sampler, state->ctx, -1);
        
        // Verificar EOS
        if (llama_vocab_is_eog(state->vocab, new_token)) {
            break;
        }

        // Converter token para string usando API moderna (vocab)
        char piece[256];
        int n_chars = llama_token_to_piece(
            state->vocab,  // API moderna: usa vocab
            new_token,
            piece,
            sizeof(piece),
            0,      // lstrip
            false   // special
        );

        if (n_chars > 0 && out_pos + n_chars < max_output_len - 1) {
            memcpy(output + out_pos, piece, n_chars);
            out_pos += n_chars;
            output[out_pos] = '\0';
            n_generated++;
        }

        // Decodificar o novo token
        struct llama_batch token_batch = llama_batch_get_one(&new_token, 1);
        token_batch.pos[0] = current_pos;
        token_batch.logits[0] = 1;

        int result = llama_decode(state->ctx, token_batch);
        if (result != 0) {
            fprintf(stderr, "Erro: falha no decode do token %d (result=%d)\n", i, result);
            break;
        }

        current_pos++;
    }

    return n_generated;
}

__declspec(dllexport) void llama_cleanup(LlamaState *state) {
    if (state) {
        if (state->sampler) llama_sampler_free(state->sampler);
        if (state->ctx) llama_free(state->ctx);
        if (state->model) llama_model_free(state->model);
        free(state);
    }
}
