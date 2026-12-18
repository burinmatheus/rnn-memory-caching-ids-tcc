"""Feature 016: causal intervention on the cache of the feature 013 GRU + Memory Caching.

No model is trained. The twelve sealed `gru_mc` checkpoints of feature 013 (L = 1024 and 4096,
seeds 42-47) score the feature 007 probe Validation in three conditions over the same matched
pairs: the original cache, the final state swapped for the pair's, and the older cached states
swapped for the pair's. The paired bootstrap of the PR-AUC differences classifies each run as
using the cache at inference or not (spec, Hypothesis handling).
"""
