#include "llama.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#define ORN_API __declspec(dllexport)

static struct llama_model       *g_model = NULL;
static struct llama_context     *g_ctx   = NULL;
static const struct llama_vocab *g_vocab = NULL;

ORN_API int orn_minimal_init(const char *model_path, int n_ctx, int n_threads)
{
    if (!model_path) return -10;

    llama_backend_init();

    struct llama_model_params mparams = llama_model_default_params();
    mparams.n_gpu_layers = 0;
    g_model = llama_model_load_from_file(model_path, mparams);
    if (!g_model) {
        fprintf(stderr, "[MINIMAL] falha ao carregar modelo\n");
        return -1;
    }

    g_vocab = llama_model_get_vocab(g_model);
    if (!g_vocab) return -2;

    struct llama_context_params cparams = llama_context_default_params();
    cparams.n_ctx     = (n_ctx > 0) ? n_ctx : 512;
    cparams.n_threads = (n_threads > 0) ? n_threads : 2;
    cparams.n_batch   = 32;
    cparams.n_ubatch  = 32;

    g_ctx = llama_init_from_model(g_model, cparams);
    if (!g_ctx) {
        fprintf(stderr, "[MINIMAL] falha ao criar contexto\n");
        return -3;
    }

    fprintf(stderr, "[MINIMAL] init OK\n");
    return 0;
}

ORN_API int orn_minimal_test_decode(const char *text)
{
    if (!g_ctx || !g_vocab || !text) return -1;

    llama_token tokens[64];
    int n = llama_tokenize(
        g_vocab, text, (int)strlen(text),
        tokens, 64, true, false
    );
    if (n <= 0) {
        fprintf(stderr, "[MINIMAL] tokenize falhou: %d\n", n);
        return -2;
    }
    fprintf(stderr, "[MINIMAL] tokenizado: %d tokens, primeiro=%d\n", n, tokens[0]);

    struct llama_batch batch = llama_batch_init(n, 0, 1);
    if (!batch.token || !batch.pos || !batch.n_seq_id || !batch.seq_id || !batch.logits) {
        fprintf(stderr, "[MINIMAL] ERRO: batch com campos NULL\n");
        llama_batch_free(batch);
        return -3;
    }

    for (int i = 0; i < n; i++) {
        batch.token[i]     = tokens[i];
        batch.pos[i]       = i;
        batch.n_seq_id[i]  = 1;
        batch.seq_id[i][0] = 0;
        batch.logits[i]    = 0;
    }
    batch.logits[n - 1] = 1;

    fprintf(stderr, "[MINIMAL] chamando llama_decode...\n");
    int result = llama_decode(g_ctx, batch);
    fprintf(stderr, "[MINIMAL] llama_decode retornou: %d\n", result);

    llama_batch_free(batch);
    return (result == 0) ? 1 : -5;
}

ORN_API void orn_minimal_free(void)
{
    if (g_ctx)   { llama_free(g_ctx);         g_ctx   = NULL; }
    if (g_model) { llama_model_free(g_model); g_model = NULL; }
    g_vocab = NULL;
    llama_backend_free();
}
