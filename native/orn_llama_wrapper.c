#include "orn_llama_wrapper.h"
#include "orn_optimizer.h"
#include "llama.h"

#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>

#define ORN_MAX_PROMPT_TOKENS 8192
#define ORN_MAX_PIECE_BYTES  512

static struct llama_model       * g_model   = NULL;
//static struct llama_context     * g_ctx     = NULL;
static struct llama_context     * g_ctx;     /* ou nome similar */
static int g_n_ctx;
static struct llama_sampler     * g_smpl    = NULL;
static const struct llama_vocab * g_vocab   = NULL;
static int g_ready = 0;

static llama_token g_history_tokens[ORN_MAX_PROMPT_TOKENS];
static int g_history_len = 0;

static int g_saved_n_ctx = 256;
static int g_saved_n_threads = 2;

static struct llama_batch g_batch;
static int g_batch_size = 0;
static int g_batch_ready = 0;

static void orn_silent_log_callback(enum ggml_log_level level, const char * text, void * user_data)
{
    (void)user_data;
    if (level >= GGML_LOG_LEVEL_WARN) {
        fprintf(stderr, "[LLAMA-C] %s", text);
    }
}

void orn_free(void)
{
    if (g_smpl) {
        llama_sampler_free(g_smpl);
        g_smpl = NULL;
    }

    if (g_ctx) {
        llama_free(g_ctx);
        g_ctx = NULL;
    }

    if (g_model) {
        llama_model_free(g_model);
        g_model = NULL;
    }

    if (g_batch_ready) {
        llama_batch_free(g_batch);
        g_batch_ready = 0;
    }

    g_vocab = NULL;
    g_ready = 0;

    llama_backend_free();
}

int orn_init(const char* model_path, int n_ctx, int n_threads)
{
    if (!model_path || !model_path[0]) return -10;
    if (g_ready) orn_free();

    llama_log_set(orn_silent_log_callback, NULL);
    llama_backend_init();

    g_saved_n_ctx = n_ctx;
    g_saved_n_threads = n_threads;

    struct llama_model_params mparams = llama_model_default_params();
    mparams.n_gpu_layers = 0;

    g_model = llama_model_load_from_file(model_path, mparams);
    if (!g_model) {
        fprintf(stderr, "[ORN_NATIVE] llama_model_load_from_file falhou ao carregar: '%s'\n", model_path);
        orn_free();
        return -1;
    }

    g_vocab = llama_model_get_vocab(g_model);
    if (!g_vocab) { orn_free(); return -2; }

    struct llama_context_params cparams = llama_context_default_params();
    cparams.n_ctx = (n_ctx > 0) ? n_ctx : 1024;
    cparams.n_batch = 64;
    cparams.n_ubatch = 64;
    cparams.n_threads = (n_threads > 0) ? n_threads : 2;
    cparams.n_threads_batch = cparams.n_threads;

    g_ctx = llama_init_from_model(g_model, cparams);
    g_n_ctx = n_ctx;
    
    if (!g_ctx) { orn_free(); return -3; }

    struct llama_sampler_chain_params sparams = llama_sampler_chain_default_params();
    g_smpl = llama_sampler_chain_init(sparams);
    if (!g_smpl) { orn_free(); return -4; }

    g_batch_size = (g_saved_n_threads <= 2) ? 32 : 64;

    g_batch = llama_batch_init(g_batch_size, 0, 1);

    if (!g_batch.token || !g_batch.pos || !g_batch.n_seq_id || !g_batch.seq_id || !g_batch.logits) {
        orn_free();
        return -5;
    }

    g_batch_ready = 1;

    int32_t n_vocab = llama_vocab_n_tokens(g_vocab);
    // Temperatura mais baixa = mais determinístico
    llama_sampler_chain_add(g_smpl, llama_sampler_init_temp(0.2f));
    // Top-p sampling
    llama_sampler_chain_add(g_smpl, llama_sampler_init_top_p(0.9f, 1));
    // Min-p para filtrar tokens improváveis
    llama_sampler_chain_add(g_smpl, llama_sampler_init_min_p(0.05f, 1));
    // Penalties suaves
    llama_sampler_chain_add(g_smpl, llama_sampler_init_penalties(n_vocab, 64, 1.1f, 0.0f, 0.0f));
    // Distribuição final
    llama_sampler_chain_add(g_smpl, llama_sampler_init_dist((uint32_t)time(NULL)));

    g_ready = 1;
    return 0;
}

/* ────────────────────────────────────────────────────────────────────
 * M5.1 — KV Cache Persistence (2026-12-02)
 * Protocolo: ProDeNov 5.4 (integridade de dados).
 * Referência: blitz_numpyless_research.md § M5.1.
 * ──────────────────────────────────────────────────────────────────── */

/* Header binário 64 bytes, little-endian (x86-64 Windows). */
#pragma pack(push, 1)
typedef struct {
    unsigned char      magic[8];          /* "ORNKV\0\0\0" */
    unsigned int       version;           /* = 1 */
    unsigned int       n_ctx;             /* contexto no momento do save */
    unsigned char      model_hash_16[16]; /* SHA256(model.gguf)[:16] */
    unsigned int       crc32;             /* CRC32 IEEE 802.3 do payload */
    unsigned long long payload_size;      /* bytes de llama_state_get_data */
    unsigned char      reserved[20];      /* zeros — reserva p/ flags futuras */
} orn_kv_header_t;
#pragma pack(pop)

#define ORN_ERR_NULL_ARG      -1
#define ORN_ERR_NOT_INIT      -2
#define ORN_ERR_BAD_MAGIC     -3
#define ORN_ERR_NCTX_OVERFLOW -4
#define ORN_ERR_HASH_MISMATCH -5
#define ORN_ERR_CRC_MISMATCH  -6
#define ORN_ERR_SIZE_MISMATCH -7
#define ORN_ERR_IO            -8

static unsigned char g_last_hash[16] = {0};

/* CRC32 IEEE 802.3 — implementação local, zero deps.
 * Ref: https://en.wikipedia.org/wiki/Cyclic_redundancy_check */
static unsigned int orn_crc32(const unsigned char* data, size_t len) {
    static unsigned int table[256];
    static int init = 0;
    if (!init) {
        for (unsigned int i = 0; i < 256; i++) {
            unsigned int c = i;
            for (int k = 0; k < 8; k++)
                c = (c & 1u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
            table[i] = c;
        }
        init = 1;
    }
    unsigned int crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; i++)
        crc = table[(crc ^ data[i]) & 0xFFu] ^ (crc >> 8);
    return crc ^ 0xFFFFFFFFu;
}

ORN_API void* orn_get_ctx(void) {
    return (void*)g_ctx;   /* nome da global existente — conferir no topo do .c */
}

ORN_API int orn_save_kv(const char* path, const void* model_hash_16) {
    if (!path || !model_hash_16) return ORN_ERR_NULL_ARG;
    if (!g_ctx) return ORN_ERR_NOT_INIT;

    size_t state_size = llama_state_get_size(g_ctx);
    if (state_size == 0) return ORN_ERR_SIZE_MISMATCH;

    unsigned char* payload = (unsigned char*)malloc(state_size);
    if (!payload) return ORN_ERR_IO;

    size_t written = llama_state_get_data(g_ctx, payload, state_size);
    if (written != state_size) { free(payload); return ORN_ERR_SIZE_MISMATCH; }

    orn_kv_header_t hdr;
    memset(&hdr, 0, sizeof(hdr));
    memcpy(hdr.magic, "ORNKV\0\0\0", 8);
    hdr.version = 1;
    hdr.n_ctx = (unsigned int)g_n_ctx;
    memcpy(hdr.model_hash_16, model_hash_16, 16);
    hdr.crc32 = orn_crc32(payload, state_size);
    hdr.payload_size = (unsigned long long)state_size;

    FILE* f = fopen(path, "wb");
    if (!f) { free(payload); return ORN_ERR_IO; }
    if (fwrite(&hdr, sizeof(hdr), 1, f) != 1 ||
        fwrite(payload, 1, state_size, f) != state_size) {
        fclose(f); free(payload); return ORN_ERR_IO;
    }
    fclose(f);
    free(payload);
    memcpy(g_last_hash, model_hash_16, 16);
    return 0;
}

ORN_API int orn_load_kv(const char* path, const void* model_hash_16) {
    if (!path || !model_hash_16) return ORN_ERR_NULL_ARG;
    if (!g_ctx) return ORN_ERR_NOT_INIT;

    FILE* f = fopen(path, "rb");
    if (!f) return ORN_ERR_IO;

    orn_kv_header_t hdr;
    if (fread(&hdr, sizeof(hdr), 1, f) != 1) { fclose(f); return ORN_ERR_IO; }
    if (memcmp(hdr.magic, "ORNKV\0\0\0", 8) != 0) { fclose(f); return ORN_ERR_BAD_MAGIC; }
    if (hdr.version != 1)                        { fclose(f); return ORN_ERR_BAD_MAGIC; }
    if (memcmp(hdr.model_hash_16, model_hash_16, 16) != 0) {
        fclose(f); return ORN_ERR_HASH_MISMATCH;
    }
    if (hdr.n_ctx > (unsigned int)g_n_ctx) {
        fclose(f); return ORN_ERR_NCTX_OVERFLOW;
    }
    if (hdr.n_ctx < (unsigned int)g_n_ctx) {
        fprintf(stderr,
            "[ORN] aviso: cache tem n_ctx=%u, atual=%u. Aplicando truncado.\n",
            hdr.n_ctx, (unsigned)g_n_ctx);
    }

    unsigned char* payload = (unsigned char*)malloc((size_t)hdr.payload_size);
    if (!payload) { fclose(f); return ORN_ERR_IO; }
    if (fread(payload, 1, (size_t)hdr.payload_size, f) != (size_t)hdr.payload_size) {
        fclose(f); free(payload); return ORN_ERR_IO;
    }
    fclose(f);

    if (orn_crc32(payload, (size_t)hdr.payload_size) != hdr.crc32) {
        free(payload); return ORN_ERR_CRC_MISMATCH;
    }

    size_t loaded = llama_state_set_data(g_ctx, payload, (size_t)hdr.payload_size);
    free(payload);
    if (loaded != (size_t)hdr.payload_size) return ORN_ERR_SIZE_MISMATCH;

    memcpy(g_last_hash, model_hash_16, 16);
    return 0;
}

ORN_API int orn_kv_info(int* out_ctx_size,
                        unsigned long long* out_state_size,
                        void* out_model_hash_16) {
    if (!g_ctx) return ORN_ERR_NOT_INIT;
    if (out_ctx_size)     *out_ctx_size = g_n_ctx;
    if (out_state_size)   *out_state_size = (unsigned long long)llama_state_get_size(g_ctx);
    if (out_model_hash_16) memcpy(out_model_hash_16, g_last_hash, 16);
    return 0;
}

int orn_infer(const char* prompt, int max_tokens, char* output, int output_size)
{
    if (!g_ready || !g_model || !g_smpl || !g_vocab) return -1;
    if (!prompt || !output || output_size <= 1 || max_tokens <= 0) return -2;
    if (!g_batch_ready) return -7;
    output[0] = '\0';
    llama_sampler_reset(g_smpl);

    llama_token prompt_tokens[ORN_MAX_PROMPT_TOKENS];
    int n_tokens = llama_tokenize(
        g_vocab,
        prompt,
        (int)strlen(prompt),
        prompt_tokens,
        ORN_MAX_PROMPT_TOKENS,
        true,
        true
    );
    if (n_tokens <= 0) return -3;

    orn_reuse_info reuse = orn_analyze_reuse(
        g_history_tokens, g_history_len, prompt_tokens, n_tokens
    );
    int n_past = reuse.reused_tokens;

    // Descarta tokens antigos a partir de n_past
    llama_memory_t mem = llama_get_memory(g_ctx);
    if (mem) {
        llama_memory_seq_rm(mem, 0, n_past, -1);
    }

    struct llama_batch *batch = &g_batch;

    for (int i = n_past; i < n_tokens; i += g_batch_size) {
        int chunk = (i + g_batch_size < n_tokens) ? g_batch_size : (n_tokens - i);
        batch->n_tokens = chunk;
        for (int j = 0; j < chunk; ++j) {
            batch->token[j] = prompt_tokens[i + j];
            batch->pos[j] = i + j;
            batch->n_seq_id[j] = 1;
            batch->seq_id[j][0] = 0;
            batch->logits[j] = 0;
        }
        batch->logits[chunk - 1] = 1;
        if (llama_decode(g_ctx, *batch) != 0) {
            return -5;
        }
    }

    int out_pos = 0;
    for (int i = 0; i < max_tokens; ++i) {
        llama_token new_token = llama_sampler_sample(g_smpl, g_ctx, -1);
        if (new_token == llama_vocab_eos(g_vocab)) break;
        llama_sampler_accept(g_smpl, new_token);

        char piece[ORN_MAX_PIECE_BYTES];
        int n = llama_token_to_piece(
            g_vocab,
            new_token,
            piece,
            sizeof(piece),
            0,
            true
        );
        
        if (n > 0 && out_pos + n < output_size - 1) {
            piece[n] = '\0';
            if (strstr(piece, "stopgen") != NULL || strstr(piece, "| stopgen |") != NULL) {
                break;
            }
            memcpy(output + out_pos, piece, n);
            out_pos += n;
        }

        batch->n_tokens = 1;
        batch->token[0] = new_token;
        batch->pos[0] = n_tokens + i;
        batch->n_seq_id[0] = 1;
        batch->seq_id[0][0] = 0;
        batch->logits[0] = 1;
        if (llama_decode(g_ctx, *batch) != 0) {
            return -6;
        }
    }

    output[out_pos] = '\0';
    if (n_tokens <= ORN_MAX_PROMPT_TOKENS) {
        memcpy(g_history_tokens, prompt_tokens, n_tokens * sizeof(llama_token));
        g_history_len = n_tokens;
    }
    return out_pos;
}

int orn_infer_stream(const char* prompt, int max_tokens,
                     orn_token_cb callback, void* user_data)
{
    if (!g_ready || !g_model || !g_smpl || !g_vocab) return -1;
    if (!prompt || !callback || max_tokens <= 0)      return -2;
    if (!g_batch_ready)                                return -7;

    llama_sampler_reset(g_smpl);
    llama_token prompt_tokens[ORN_MAX_PROMPT_TOKENS];
    int n_tokens = llama_tokenize(
        g_vocab, prompt, (int)strlen(prompt),
        prompt_tokens, ORN_MAX_PROMPT_TOKENS, true, true
    );

    if (n_tokens <= 0) return -3;

    orn_reuse_info reuse = orn_analyze_reuse(
        g_history_tokens, g_history_len, prompt_tokens, n_tokens
    );

    /* Reutiliza o prefixo comum e remove o restante do KV cache. */
    int n_past = reuse.reused_tokens;

    llama_memory_t mem = llama_get_memory(g_ctx);

    if (!mem) {
        fprintf(stderr,
            "[ORN_NATIVE] stream: memoria KV indisponivel\n");
        return -8;
    }

    llama_memory_seq_rm(mem, 0, n_past, -1);

    fprintf(stderr,
        "[ORN_NATIVE] stream: history=%d reuse=%d new=%d\n",
        g_history_len,
        n_past,
        n_tokens - n_past
    );

    struct llama_batch *batch = &g_batch;

    for (int i = n_past; i < n_tokens; i += g_batch_size) {
        int chunk = (i + g_batch_size < n_tokens) ? g_batch_size : (n_tokens - i);
        batch->n_tokens = chunk;
        for (int j = 0; j < chunk; ++j) {
            batch->token[j]     = prompt_tokens[i + j];
            batch->pos[j]       = i + j;
            batch->n_seq_id[j]  = 1;
            batch->seq_id[j][0] = 0;
            batch->logits[j]    = 0;
        }
        batch->logits[chunk - 1] = 1;
        if (llama_decode(g_ctx, *batch) != 0) return -5;
    }

    char piece[ORN_MAX_PIECE_BYTES];
    int  n_generated = 0;
    for (int i = 0; i < max_tokens; ++i) {
        llama_token tok = llama_sampler_sample(g_smpl, g_ctx, -1);
        if (tok == llama_vocab_eos(g_vocab)) break;
        llama_sampler_accept(g_smpl, tok);

        int n = llama_token_to_piece(g_vocab, tok, piece, sizeof(piece) - 1, 0, true);
        
        if (n > 0) {
            piece[n] = '\0';
            if (strstr(piece, "stopgen") != NULL || strstr(piece, "| stopgen |") != NULL) {
                break;
            }
            if (callback(piece, n, user_data) != 0) break;
        }

        batch->n_tokens      = 1;
        batch->token[0]      = tok;
        batch->pos[0]        = n_tokens + i;
        batch->n_seq_id[0]   = 1;
        batch->seq_id[0][0]  = 0;
        batch->logits[0]     = 1;
        if (llama_decode(g_ctx, *batch) != 0) return -5;
        n_generated++;
    }

    int total = n_tokens + n_generated;
    if (total > ORN_MAX_PROMPT_TOKENS) total = ORN_MAX_PROMPT_TOKENS;
    
    // Copia o prompt
    memcpy(g_history_tokens, prompt_tokens,
           (n_tokens < ORN_MAX_PROMPT_TOKENS ? n_tokens : ORN_MAX_PROMPT_TOKENS)
           * sizeof(llama_token));
    
    // CORREÇÃO: Só atualiza o tamanho para n_tokens (já que é só isso que está no array).
    // Se quiser salvar a resposta gerada também, você precisaria copiar as variáveis 'tok' do loop.
    g_history_len = n_tokens; 
    return 0;
}
