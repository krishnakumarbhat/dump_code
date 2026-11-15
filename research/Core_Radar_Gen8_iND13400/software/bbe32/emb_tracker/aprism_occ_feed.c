/* A-PRISM tracker-side occupancy feed. See aprism_occ_feed.h. */
#include "aprism_occ_feed.h"

#include <math.h>
#include <stddef.h>

static int32_t occ_clampi(int32_t v, int32_t lo, int32_t hi)
{
    return (v < lo) ? lo : ((v > hi) ? hi : v);
}

int32_t AprismOccFeed_Publish(AprismOccMask_T *mask, const AprismOccFeedCfg_T *cfg,
                              const AprismOccTrack_T *tracks, int32_t n_tracks)
{
    int32_t i, marked = 0;
    if ((mask == NULL) || (mask->bits == NULL)) {
        return 0;
    }
    /* Lifecycle: the mask describes exactly one scan. Always clear first. */
    Aprism_OccClear(mask);
    if ((cfg == NULL) || (tracks == NULL) || (n_tracks <= 0) ||
        !(cfg->range_res_m > 0.0f) || (cfg->n_cells <= 0) || (cfg->n_cells > 64)) {
        return 0;
    }
    for (i = 0; i < n_tracks; i++) {
        const AprismOccTrack_T *t = &tracks[i];
        int32_t rc, ac, hr, ha;
        float fr;
        if (!t->confirmed) {
            continue;
        }
        if (!isfinite(t->range_m) || !isfinite(t->cell) ||
            !isfinite(t->sigma_r_m) || !isfinite(t->sigma_cell)) {
            continue; /* a NaN track must never reach the mask */
        }
        fr = t->range_m / cfg->range_res_m;
        if ((fr < 0.0f) || (fr >= (float)mask->nbins) ||
            (t->cell < 0.0f) || (t->cell >= (float)cfg->n_cells)) {
            continue; /* predicted outside the map: nothing to protect */
        }
        rc = (int32_t)floorf(fr + 0.5f);
        ac = (int32_t)floorf(t->cell + 0.5f);
        hr = (int32_t)ceilf(cfg->gate_sigma * fabsf(t->sigma_r_m) / cfg->range_res_m);
        ha = (int32_t)ceilf(cfg->gate_sigma * fabsf(t->sigma_cell));
        hr = occ_clampi(hr, cfg->min_half_r, cfg->max_half_r);
        ha = occ_clampi(ha, cfg->min_half_a, cfg->max_half_a);
        /* Aprism_OccMark clips to [0, nbins) x [0, 63]; clip cells to n_cells. */
        Aprism_OccMark(mask, rc - hr, rc + hr, occ_clampi(ac - ha, 0, cfg->n_cells - 1),
                       occ_clampi(ac + ha, 0, cfg->n_cells - 1));
        marked++;
    }
    return marked;
}
