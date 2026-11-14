/* A-PRISM adaptive CFAR layer: dual-loop floor/R0 + Occupancy-BLUE weights.
 * Self-contained C99 (stdint/stdbool/string/math only). Zero heap: caller
 * owns all buffers. Feature flag APRISM_ADAPTIVE_CFAR_ENABLE gates hooks.
 * Verified by aprism_host_tests/test_adaptive_cfar.c (clang host run).
 */
#ifndef APPL_ADAPTIVE_CFAR_H
#define APPL_ADAPTIVE_CFAR_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Dual-loop tunables (Run 2 values). */
#define APRISM_CFAR_EMA_LAMBDA   (0.02f)
#define APRISM_CFAR_R0_SMALL     (8)
#define APRISM_CFAR_R0_MID       (16)
#define APRISM_CFAR_R0_LARGE     (32)
#define APRISM_CFAR_WALL_MULT    (12.0f)
#define APRISM_CFAR_MEDIAN_RESCALE (1.442695f) /* 1/ln2: median->mean for Exp */
#define APRISM_CFAR_MAX_BINS     (1024)
#define APRISM_CFAR_MAX_REFS     (64)

typedef struct AprismCfarCfg_Tag {
    float ema_lambda;      /* slow-loop rate */
    float wall_mult;       /* wall/skirt regime threshold x global median */
    float pfa;             /* target false-alarm probability */
    bool  blue_enable;     /* false: plain CA weights (backward compatible) */
} AprismCfarCfg_T;

typedef struct AprismCfarState_Tag {
    const AprismCfarCfg_T *cfg;
    float *floor;          /* caller buffer [nbins] */
    int32_t nbins;
    uint8_t mof2_hist;     /* 1-bit transition history per call site */
} AprismCfarState_T;

/* Median of a[0..n) using caller scratch[0..n). */
float Aprism_Median(const float *a, float *scratch, int32_t n);

/* Slow-loop floor update for one range bin over track-free doppler cells. */
void Aprism_DualLoopFloor(AprismCfarState_T *st, int32_t r,
                          const float *row, const uint8_t *free_mask, int32_t nd,
                          float *scratch);

/* Span-heterogeneity R0 selection. */
int32_t Aprism_SelectR0(float span, float tau1, float tau2);

/* BLUE weights: beta = (m/v)/sum(m^2/v), m = 1+pi*s. */
void Aprism_BlueWeights(const float *pi, const float *snr, float *beta, int32_t n);

/* Threshold multiplier for Pfa*: solve sum ln(1+a*b) + ln(Pfa) = 0. */
float Aprism_AlphaForPfa(const float *beta, int32_t n, float pfa_star);

/* Classical CA factor (all-beta-equal special case). */
float Aprism_CaAlpha(int32_t n, float pfa_star);

/* ---- Track-conditioned occupancy mask (previous-scan tracker prediction) ----
 * One 64-bit word per range bin, bit a = angle/doppler cell a is expected to
 * hold target energy. Caller owns the buffer. The tracker marks the predicted
 * cells of its confirmed tracks once per scan; CFAR reads the row. */
typedef struct AprismOccMask_Tag {
    uint64_t *bits;        /* caller buffer [nbins] */
    int32_t nbins;
} AprismOccMask_T;
void Aprism_OccClear(AprismOccMask_T *m);
/* Mark the inclusive cell box [r_lo..r_hi] x [a_lo..a_hi] (clipped). */
void Aprism_OccMark(AprismOccMask_T *m, int32_t r_lo, int32_t r_hi, int32_t a_lo, int32_t a_hi);
/* Expand row r into free_mask[0..n) (1 = track-free) and pi[0..n) (= pd where
 * occupied, 0 elsewhere). Returns the number of occupied cells. NULL mask or an
 * out-of-range row gives all-free (baseline behaviour). */
int32_t Aprism_OccRow(const AprismOccMask_T *m, int32_t r, uint8_t *free_mask, float *pi,
                      int32_t n, float pd);
/* Reference-cell exclusion: mean of row over the window |j - cut| in
 * (guard, guard + half] using only track-free cells. If fewer than min_refs
 * free cells remain the plain cell-averaging window is used instead (never an
 * empty reference). *n_used receives the number of cells averaged. */
float Aprism_OccAwareRef(const float *row, const uint8_t *free_mask, int32_t n, int32_t cut,
                         int32_t guard, int32_t half, int32_t min_refs, int32_t *n_used);

#ifdef __cplusplus
}
#endif

#endif /* APPL_ADAPTIVE_CFAR_H */
