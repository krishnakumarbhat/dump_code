#!/usr/bin/env bash
# Host build + run of every A-PRISM test with gcc/g++ (Linux). Run from anywhere.
# This is a PC build of the kernels, not a firmware (Xtensa) build.
set -u
cd "$(dirname "$0")/.."
OUT=$(mktemp -d); FAIL=0
CF="-std=c99 -Wall -Wextra -O1"
t() { # src dir test
  gcc $CF -I "$2" "$2/$1" aprism_host_tests/$3.c -o "$OUT/$3" -lm && "$OUT/$3" | tail -1 || { FAIL=$((FAIL+1)); echo "FAIL $3"; }
}
t appl_adaptive_cfar.c software/bbe32/rdd_proc/imp/src test_adaptive_cfar
t residual_track_ifc.c software/bbe32/src test_residual
t cdc_priority.c software/bbe32/src test_cdc_priority
t ghost_calib.c software/bbe32/dyn_alignment test_ghost_calib
t ghost_assoc_enabler.c software/bbe32/emb_tracker test_assoc_enabler
gcc $CF -I software/bbe32/rdd_proc/imp/src -I software/bbe32/src -I software/bbe32/dyn_alignment \
  software/bbe32/rdd_proc/imp/src/appl_adaptive_cfar.c software/bbe32/src/cdc_priority.c \
  software/bbe32/dyn_alignment/ghost_calib.c aprism_host_tests/test_ab_compare.c -o "$OUT/test_ab_compare" -lm \
  && "$OUT/test_ab_compare" | tail -1 || { FAIL=$((FAIL+1)); echo "FAIL test_ab_compare"; }
gcc $CF -I software/bbe32/rdd_proc/imp/src -I software/bbe32/emb_tracker \
  software/bbe32/rdd_proc/imp/src/appl_adaptive_cfar.c software/bbe32/emb_tracker/aprism_occ_feed.c \
  aprism_host_tests/test_occ_feed.c -o "$OUT/test_occ_feed" -lm \
  && "$OUT/test_occ_feed" | tail -1 || { FAIL=$((FAIL+1)); echo "FAIL test_occ_feed"; }
DC=../core-resim-dc-emb-library
gcc $CF -c software/bbe32/rdd_proc/imp/src/appl_adaptive_cfar.c -o "$OUT/cfar.o" \
 && gcc $CF -c software/bbe32/src/cdc_priority.c -o "$OUT/cdc.o" \
 && g++ -std=c++17 -Wall -Wextra -O1 -I aprism_host_tests -I software/bbe32/rdd_proc/imp/src -I software/bbe32/src \
      -I $DC/DC_SIL/sil_wrappers -I $DC/Application/F360Tracker/F360TrackerLib/Fusion360/include \
      aprism_host_tests/test_stream_e2e.cpp "$OUT/cfar.o" "$OUT/cdc.o" -o "$OUT/test_stream_e2e" -lm \
 && "$OUT/test_stream_e2e" "${1:-aprism_host_tests/stream_e2e_metrics.json}" || { FAIL=$((FAIL+1)); echo "FAIL test_stream_e2e"; }
echo "RESULT: $FAIL failures"
exit $FAIL
