/* Host test 8: tracker-side occupancy feed -> mask -> CFAR reference (closed loop).
 * Deterministic synthetic data. Proves the producer contract, not vehicle performance. */
#include <stdint.h>
#include <string.h>
#include "aprism_occ_feed.h"
#include "aprism_test.h"

#define NB 32
#define NC 64

static int popcount_all(const uint64_t *b)
{
    int r, a, n = 0;
    for (r = 0; r < NB; r++) for (a = 0; a < 64; a++) n += (int)((b[r] >> a) & 1U);
    return n;
}

int main(void)
{
    uint64_t bits[NB];
    AprismOccMask_T m = {bits, NB};
    AprismOccFeedCfg_T cfg = {0.5f, 2.0f, 1, 1, 3, 4, NC};
    AprismOccTrack_T tr[6];
    uint8_t free_mask[NC];
    float pi[NC], row[NC];
    int32_t n, used, i, trial, det_base = 0, det_occ = 0, fa_base = 0, fa_occ = 0;
    const int32_t trials = 2000;

    memset(tr, 0, sizeof tr);
    /* 0: confirmed, r=5.0m -> bin 10, cell 20, tight -> min half box 1x1 => 3x3 */
    tr[0] = (AprismOccTrack_T){5.0f, 20.0f, 0.05f, 0.1f, true};
    /* 1: tentative: must NOT be marked */
    tr[1] = (AprismOccTrack_T){8.0f, 40.0f, 0.05f, 0.1f, false};
    /* 2: confirmed but NaN: must NOT be marked */
    tr[2] = (AprismOccTrack_T){NAN, 10.0f, 0.1f, 0.1f, true};
    /* 3: confirmed, beyond the map: not marked */
    tr[3] = (AprismOccTrack_T){100.0f, 10.0f, 0.1f, 0.1f, true};
    /* 4: confirmed, huge uncertainty: capped at 3x4 half box => 7x9 = 63 cells */
    tr[4] = (AprismOccTrack_T){10.0f, 32.0f, 50.0f, 50.0f, true};
    /* 5: confirmed at the edge: clipped, no wrap */
    tr[5] = (AprismOccTrack_T){0.0f, 63.0f, 0.05f, 0.1f, true};

    memset(bits, 0xFF, sizeof bits); /* stale garbage from a "previous scan" */
    n = AprismOccFeed_Publish(&m, &cfg, tr, 6);
    APRISM_CHECK(n == 3);
    APRISM_CHECK(popcount_all(bits) == 9 + 63 + 4); /* 3x3 + 7x9 + clipped 2x2 */
    APRISM_CHECK((bits[10] >> 20) & 1U);
    APRISM_CHECK(((bits[16] >> 40) & 1U) == 0U);           /* tentative absent */
    APRISM_CHECK((bits[0] >> 63) & 1U);
    APRISM_CHECK(((bits[0] >> 0) & 1U) == 0U);             /* no wrap-around */
    printf("[feed] marked=%d cells=%d\n", (int)n, popcount_all(bits));

    /* Lifecycle: a track that disappears must not persist into the next scan. */
    n = AprismOccFeed_Publish(&m, &cfg, tr, 1);
    APRISM_CHECK(n == 1 && popcount_all(bits) == 9);
    n = AprismOccFeed_Publish(&m, &cfg, NULL, 0);
    APRISM_CHECK(n == 0 && popcount_all(bits) == 0);
    /* Invalid config clears and marks nothing; NULL mask is a no-op. */
    cfg.range_res_m = 0.0f;
    memset(bits, 0xFF, sizeof bits);
    APRISM_CHECK(AprismOccFeed_Publish(&m, &cfg, tr, 6) == 0 && popcount_all(bits) == 0);
    APRISM_CHECK(AprismOccFeed_Publish(NULL, &cfg, tr, 6) == 0);
    cfg.range_res_m = 0.5f;

    /* Closed loop: weak target at cell 20 next to a strong TRACKED target at
     * cell 24 (inside the CA reference window). Baseline CA is masked by the
     * neighbour; with the tracker feed the neighbour is excluded. */
    tr[0] = (AprismOccTrack_T){5.0f, 24.0f, 0.05f, 0.3f, true};
    for (trial = 0; trial < trials; trial++) {
        float ref_b, ref_o, thr = 12.0f; /* fixed multiplier, same for both arms */
        uint8_t all_free[NC];
        for (i = 0; i < NC; i++) {
            double g1 = aprism_gauss(), g2 = aprism_gauss();
            row[i] = (float)(0.5 * (g1 * g1 + g2 * g2)); /* exp(1) noise power */
            all_free[i] = 1U;
        }
        row[20] += 40.0f;   /* weak target under test (16 dB) */
        row[24] += 1000.0f; /* strong tracked neighbour (30 dB) */
        AprismOccFeed_Publish(&m, &cfg, tr, 1);
        Aprism_OccRow(&m, 10, free_mask, pi, NC, 0.9f);
        ref_b = Aprism_OccAwareRef(row, all_free, NC, 20, 1, 6, 4, &used);
        ref_o = Aprism_OccAwareRef(row, free_mask, NC, 20, 1, 6, 4, &used);
        det_base += (row[20] > thr * ref_b);
        det_occ += (row[20] > thr * ref_o);
        /* false-alarm arm: empty cell 50, far from every track */
        ref_b = Aprism_OccAwareRef(row, all_free, NC, 50, 1, 6, 4, &used);
        ref_o = Aprism_OccAwareRef(row, free_mask, NC, 50, 1, 6, 4, &used);
        fa_base += (row[50] > thr * ref_b);
        fa_occ += (row[50] > thr * ref_o);
    }
    printf("[closed-loop] Pd masked-by-neighbour: baseline=%.3f feed=%.3f; FA away from tracks: baseline=%d feed=%d of %d\n",
           (double)det_base / trials, (double)det_occ / trials, (int)fa_base, (int)fa_occ, (int)trials);
    APRISM_CHECK(det_occ > det_base + trials / 2); /* feed recovers the masked target */
    APRISM_CHECK(fa_occ == fa_base);               /* identical where no track is predicted */
    APRISM_REPORT("test_occ_feed");
}
