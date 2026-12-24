/* Pico real de FMA em float32 (AVX2) nesta maquina.
 * Compilar: gcc -O2 -mavx2 -mfma -fopenmp pico.c -o pico.exe
 */
#include <immintrin.h>
#include <omp.h>
#include <stdio.h>

#define ITER 400000000LL
#define ACC(X) X(0) X(1) X(2) X(3) X(4) X(5) X(6) X(7) X(8) X(9)

/* 10 acumuladores independentes mantem as duas unidades FMA ocupadas */
static float kernel(float semente)
{
    const __m256 x = _mm256_set1_ps(0.999999f);
    const __m256 y = _mm256_set1_ps(semente * 1e-6f);
#define INI(i) __m256 a##i = _mm256_set1_ps(semente + i);
    ACC(INI)
    for (long long n = 0; n < ITER; n++) {
#define FMA(i) a##i = _mm256_fmadd_ps(a##i, x, y);
        ACC(FMA)
    }
#define SOMA(i) a0 = _mm256_add_ps(a0, a##i);
    SOMA(1) SOMA(2) SOMA(3) SOMA(4) SOMA(5) SOMA(6) SOMA(7) SOMA(8) SOMA(9)
    float saida[8];
    _mm256_storeu_ps(saida, a0);
    return saida[0];
}

int main(void)
{
    /* volatile impede o compilador de calcular tudo na compilacao */
    volatile float semente = 1.0f;

    for (int threads = 1; threads <= 2; threads++) {
        float soma = 0.0f;
        double t0 = omp_get_wtime();
#pragma omp parallel num_threads(threads) reduction(+ : soma)
        soma += kernel(semente);
        double s = omp_get_wtime() - t0;
        /* 10 FMA x 8 floats x 2 operacoes por iteracao */
        double gflops = 160.0 * ITER * threads / s / 1e9;
        printf("%d thread(s): %7.1f GFLOPS  (%.2f s, controle %g)\n",
               threads, gflops, s, soma);
    }
    return 0;
}