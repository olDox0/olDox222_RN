#ifndef ORN_LLAMA_WRAPPER_H
#define ORN_LLAMA_WRAPPER_H

#ifdef _WIN32
  #define ORN_API __declspec(dllexport)
#else
  #define ORN_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

ORN_API int  orn_init(const char* model_path, int n_ctx, int n_threads);
ORN_API int  orn_infer(const char* prompt, int max_tokens, char* output, int output_size);

typedef int (*orn_token_cb)(const char* piece, int n_bytes, void* user_data);
ORN_API int  orn_infer_stream(const char* prompt, int max_tokens,
                              orn_token_cb callback, void* user_data);

ORN_API void orn_free(void);
ORN_API int  orn_reload_model(const char* new_model_path, int n_ctx, int n_threads);

ORN_API void* orn_get_ctx(void);
ORN_API int   orn_save_kv(const char* path, const void* model_hash_16);
ORN_API int   orn_load_kv(const char* path, const void* model_hash_16);
ORN_API int   orn_kv_info(int* out_ctx_size,
                          unsigned long long* out_state_size,
                          void* out_model_hash_16);

#ifdef __cplusplus
}
#endif
#endif
