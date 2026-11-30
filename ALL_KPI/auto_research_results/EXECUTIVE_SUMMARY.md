# Phase 1 decision record

- Continue on `branch_5009`: no application runtime, 5007/5008 config, or deployed services changed during the audit. Focus validation on capture provenance, calibrated projection where available and explicit abstention elsewhere. Keep a VLM as optional review assistance, not a ghost oracle.
- The web stack already has threaded workers, WAL setup, atomic writes and byte ranges. First quantify cold transcode, concurrent transfer duplication and remote directory walk cost; preserve streaming contracts. These are code-level hypotheses, not confirmed causes of the live failures.
- Both HPCC SSH endpoints timed out; no dataset staged, compute inventory or paired-model/load benchmark measured. No winner, best log, or toggle command yet. `Validate` has not been added, and `AI Description` is unchanged. See `BENCHMARK_EXPERIMENTS.md` for the inventory command and evidence gates.
