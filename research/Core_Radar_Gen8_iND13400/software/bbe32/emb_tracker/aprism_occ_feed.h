/* A-PRISM tracker-side occupancy feed (producer for the CFAR occupancy mask).
 *
 * Pure C99, no firmware dependencies: converts the tracker's predicted
 * positions of CONFIRMED tracks for the next scan into Aprism_OccMark() boxes.
 * Scan lifecycle (one call per scan, before the first CFAR row of that scan):
 *     AprismOccFeed_Publish() = Aprism_OccClear() + one Aprism_OccMark() per
 *     confirmed track.
 * Status: HOST-VERIFIED ONLY (aprism_host_tests/test_occ_feed.c). The firmware
 * call site (tracker core -> DSP CFAR, see Appl_Cfar_Aprism_Mark_Track) is the
 * code owner's to place; until it is called the mask stays empty and CFAR
 * behaviour is unchanged.
 */
#ifndef APRISM_OCC_FEED_H
#define APRISM_OCC_FEED_H

#include <stdbool.h>
#include <stdint.h>
#include "appl_adaptive_cfar.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct AprismOccTrack_Tag {
    float range_m;      /* predicted range at next scan mid-dwell [m] */
    float cell;         /* predicted angle/doppler cell (fractional, 0..n_cells) */
    float sigma_r_m;    /* 1-sigma range prediction uncertainty [m] */
    float sigma_cell;   /* 1-sigma cell prediction uncertainty [cells] */
    bool confirmed;     /* only confirmed tracks are published */
} AprismOccTrack_T;

typedef struct AprismOccFeedCfg_Tag {
    float range_res_m;  /* range bin size [m] (> 0) */
    float gate_sigma;   /* half-box = gate_sigma * sigma, e.g. 2.0 */
    int32_t min_half_r; /* minimum half-box in range bins (>= 0) */
    int32_t min_half_a; /* minimum half-box in cells (>= 0) */
    int32_t max_half_r; /* cap: an uncertain track must not blank the row */
    int32_t max_half_a;
    int32_t n_cells;    /* cells per row actually used (<= 64) */
} AprismOccFeedCfg_T;

/* Clear the mask and mark every confirmed, finite, in-range track.
 * Returns the number of tracks marked. NULL/invalid arguments mark nothing
 * (mask is still cleared when it is valid, so stale boxes never survive). */
int32_t AprismOccFeed_Publish(AprismOccMask_T *mask, const AprismOccFeedCfg_T *cfg,
                              const AprismOccTrack_T *tracks, int32_t n_tracks);

#ifdef __cplusplus
}
#endif
#endif /* APRISM_OCC_FEED_H */
