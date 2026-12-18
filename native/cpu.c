#include "eventgpu.h"
#include <math.h>
#include <float.h>

_Static_assert(sizeof(float)==4 && FLT_MANT_DIG==24 && FLT_RADIX==2, "requires binary32");

int eg_kernel(uint32_t op, const void *va, size_t xa, const void *vb, size_t xb,
              void *vo, size_t xo, uint32_t m, uint32_t k, uint32_t n) {
    if (!va || !vo || !m || !k || !n || op<EG_ADD || op>EG_QMM) return EG_INVALID;
    const int matrix = op>=EG_MATMUL;
    const int unary = op==EG_RELU || op==EG_SUM;
    if (!unary && !vb) return EG_INVALID;
    if (matrix) {
        if (m>4096 || k>4096 || n>4096 || (uint64_t)m*k*n>250000) return EG_INVALID;
    } else if (m!=1 || n!=1 || k>65536) return EG_INVALID;
    const size_t width = op==EG_QMM ? 1 : 4;
    const size_t count = matrix ? m*n : op>=EG_SUM ? 1 : k;
    if (count>65536 || m*k>65536 || k*n>65536 || xa!=m*k*width ||
        xb!=(unary ? 0 : k*n*width) || xo!=count*4) return EG_INVALID;
    if (op==EG_QMM) {
        const int8_t *a=va, *b=vb;
        int32_t *out=vo;
        for (uint32_t i=0;i<m;i++)
            for (uint32_t j=0;j<n;j++) {
                int32_t acc=0;
                for (uint32_t h=0;h<k;h++) acc+=a[i*k+h]*b[h*n+j];
                out[i*n+j]=acc;
            }
        return EG_OK;
    }
    const float *a=va, *b=vb;
    float *restrict out=vo;
    if (op==EG_MATMUL || op==EG_DOT) {
        /* Iterate K in order. Each tile traverses adjacent columns. */
        for (uint32_t i=0;i<m;i++)
            for (uint32_t j=0;j<n;j+=32) {
                uint32_t end = j+32<n ? j+32 : n;
                for (uint32_t x=j;x<end;x++) out[i*n+x]=0;
                for (uint32_t h=0;h<k;h++)
                    for (uint32_t x=j;x<end;x++)
                        out[i*n+x]+=a[i*k+h]*b[h*n+x];
            }
    } else if (op==EG_SUM) {
        out[0]=0;
        for (uint32_t i=0;i<k;i++) out[0]+=a[i];
    } else {
        switch (op) {
            case EG_ADD:
                for (uint32_t i=0;i<k;i++) out[i]=a[i]+b[i];
                break;
            case EG_SUB:
                for (uint32_t i=0;i<k;i++) out[i]=a[i]-b[i];
                break;
            case EG_MUL:
                for (uint32_t i=0;i<k;i++) out[i]=a[i]*b[i];
                break;
            case EG_RELU:
                for (uint32_t i=0;i<k;i++) out[i]=a[i]>0 ? a[i] : 0;
                break;
        }
    }
    for (size_t i=0;i<count;i++) if (!isfinite(out[i])) return EG_RANGE;
    return EG_OK;
}
