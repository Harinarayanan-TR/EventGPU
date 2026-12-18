// The display transform is independent of the photon integrator.
// Input is RGB radiance, output little-endian BGRA for Cairo and SDL.
pub fn convert(img: &[f32], exposure: f32) -> Vec<u32> {
    assert_eq!(img.len() % 3, 0);
    let mut dst = vec![0; img.len() / 3];
    #[cfg(target_arch = "x86_64")]
    if is_x86_feature_detected!("ssse3") {
        // SAFETY: feature was detected, buffers have exactly three channels per output pixel.
        unsafe {
            vector(img, exposure, &mut dst);
        }
        return dst;
    }
    scalar(img, exposure, &mut dst);
    dst
}
fn scalar(img: &[f32], ex: f32, dst: &mut [u32]) {
    let channel = |s: f32| {
        let x = s * ex;
        let y = x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14);
        (255. * y.min(1.).sqrt()) as u32
    };
    for (out, c) in dst.iter_mut().zip(img.chunks_exact(3)) {
        *out = 0xff000000 | channel(c[0]) << 16 | channel(c[1]) << 8 | channel(c[2]);
    }
}
#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "ssse3")]
unsafe fn vector(img: &[f32], ex: f32, dst: &mut [u32]) {
    use std::arch::x86_64::*;
    let channel = |ptr| {
        let x = _mm_mul_ps(_mm_loadu_ps(ptr), _mm_set1_ps(ex));
        let n = _mm_mul_ps(
            x,
            _mm_add_ps(_mm_mul_ps(x, _mm_set1_ps(2.51)), _mm_set1_ps(0.03)),
        );
        let d = _mm_add_ps(
            _mm_mul_ps(
                x,
                _mm_add_ps(_mm_mul_ps(x, _mm_set1_ps(2.43)), _mm_set1_ps(0.59)),
            ),
            _mm_set1_ps(0.14),
        );
        let y = _mm_min_ps(_mm_div_ps(n, d), _mm_set1_ps(1.));
        _mm_cvttps_epi32(_mm_mul_ps(_mm_sqrt_ps(y), _mm_set1_ps(255.)))
    };
    // Three consecutive four-channel loads cover four pixels exactly.
    let order = _mm_setr_epi8(2, 1, 0, -1, 5, 4, 3, -1, 8, 7, 6, -1, 11, 10, 9, -1);
    let cut = dst.len() / 4 * 4;
    for i in (0..cut).step_by(4) {
        let src = img.as_ptr().add(3 * i);
        let ab = _mm_packs_epi32(channel(src), channel(src.add(4)));
        let c = _mm_packs_epi32(channel(src.add(8)), _mm_setzero_si128());
        let bytes = _mm_packus_epi16(ab, c);
        let bgra = _mm_or_si128(_mm_shuffle_epi8(bytes, order), _mm_set1_epi32(-16777216));
        _mm_storeu_si128(dst.as_mut_ptr().add(i).cast(), bgra);
    }
    scalar(&img[cut * 3..], ex, &mut dst[cut..]);
}
#[cfg(all(test, target_arch = "x86_64"))]
mod tests {
    use super::*;
    #[test]
    fn simd_equivalence() {
        if !is_x86_feature_detected!("ssse3") {
            return;
        }
        for len in [1, 2, 3, 4, 5, 7, 1920 * 1080 + 3] {
            let pixels: Vec<f32> = (0..len * 3)
                .map(|x| ((x * 167usize) % 32768) as f32 / 4096.)
                .collect();
            let mut a = vec![0; len];
            let mut b = vec![0; len];
            for ex in [0.125, 1., 3.] {
                scalar(&pixels, ex, &mut a);
                unsafe {
                    vector(&pixels, ex, &mut b);
                }
                assert!(a == b);
            }
            if len > 10 {
                for round in 0..4 {
                    let t = std::time::Instant::now();
                    if round % 2 == 0 {
                        scalar(&pixels, 1., &mut a);
                    } else {
                        unsafe {
                            vector(&pixels, 1., &mut a);
                        }
                    }
                    std::hint::black_box(&a);
                    println!(
                        "{} pixels, {} {:.3} ms",
                        len,
                        if round % 2 == 0 { "scalar" } else { "SSSE3" },
                        t.elapsed().as_secs_f64() * 1e3
                    );
                }
            }
        }
    }
}
