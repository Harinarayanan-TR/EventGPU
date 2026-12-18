#ifndef EVENTGPU_H
#define EVENTGPU_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Contiguous host storage. Sizes in bytes. Naturally aligned, nonoverlapping
 * output. Input values are finite. On error discard the entire output. */
enum eg_opcode { EG_ADD=1, EG_SUB, EG_MUL, EG_RELU, EG_SUM, EG_DOT, EG_MATMUL, EG_QMM };
enum eg_status { EG_OK=0, EG_INVALID=1, EG_RANGE=2 };
int eg_kernel(uint32_t op, const void *a, size_t a_bytes, const void *b,
              size_t b_bytes, void *out, size_t out_bytes,
              uint32_t m, uint32_t k, uint32_t n);
#ifdef __cplusplus
}
#endif
#endif
