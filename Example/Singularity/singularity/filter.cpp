// Host-side postprocessing for the four-sample master. Preserve operation order.
// Build without contraction, fast math or reciprocal substitution.
#include <cmath>
#include <cstdint>
#include <cstddef>
#include <immintrin.h>
extern "C" int combine(float* __restrict__ a, const float* __restrict__ b, size_t n, int k) {
    if (n%4 || k<1 || k>4) return 0;
    const __m128 z=_mm_setzero_ps(), count=_mm_set1_ps(float(k));
    const __m128 biggest=_mm_set1_ps(3.4028234663852886e+38f);
    __m128 valid=_mm_cmpeq_ps(z,z);
    for(size_t i=0;i<n;i+=4){
        const auto x=_mm_loadu_ps(b+i);
        valid=_mm_and_ps(valid,_mm_and_ps(_mm_cmpge_ps(x,z),_mm_cmple_ps(x,biggest)));
        if(k==1) _mm_storeu_ps(a+i,x);
        else {
            const auto prev=_mm_loadu_ps(a+i);
            _mm_storeu_ps(a+i,_mm_add_ps(prev,_mm_div_ps(_mm_sub_ps(x,prev),count)));
        }
    }
    return _mm_movemask_ps(valid)==15;
}
extern "C" void expose(float* __restrict__ a, float* __restrict__ cap,size_t n,double ev) {
    for(size_t i=0;i<n;i++) {
        const float y=a[i]*ev;
        a[i]=y;
        cap[i]=y<6.f?y:6.f;
    }
}
extern "C" int finish(const float* __restrict__ a, const float* __restrict__ haze, uint16_t* __restrict__ rgb,size_t n,float gain) {
    if(n%8)return 0;
    const __m128 zero=_mm_setzero_ps(),one=_mm_set1_ps(1.f);
    const __m128 t=_mm_set1_ps(gain);
    const auto curve=[&](size_t i) {
        const auto x=_mm_add_ps(_mm_loadu_ps(a+i),_mm_mul_ps(_mm_set1_ps(.045f),_mm_loadu_ps(haze+i)));
        const auto num=_mm_mul_ps(x,_mm_add_ps(_mm_mul_ps(_mm_set1_ps(2.51f),x),_mm_set1_ps(.03f)));
        const auto den=_mm_add_ps(_mm_mul_ps(x,_mm_add_ps(_mm_mul_ps(_mm_set1_ps(2.43f),x),_mm_set1_ps(.59f))),_mm_set1_ps(.14f));
        const auto y=_mm_min_ps(one,_mm_max_ps(zero,_mm_div_ps(num,den)));
        return _mm_cvttps_epi32(_mm_add_ps(_mm_mul_ps(_mm_sqrt_ps(y),t),_mm_set1_ps(.5f)));
    };
    for(size_t i=0;i<n;i+=8) {
        _mm_storeu_si128(reinterpret_cast<__m128i*>(rgb+i),_mm_packus_epi32(curve(i),curve(i+4)));
    }
    return 1;
}
