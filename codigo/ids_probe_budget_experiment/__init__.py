"""Feature 013: the budget and seed control of the GRU on the feature 007 probe.

The GRU and the GRU + Memory Caching of feature 007 are trained again on the same sealed probe at
L = 1024 and 4096, with 60 epochs and six seeds (42-47), everything else as in feature 007, to
test whether the feature 007 H-B (GRU + MC L* = 4096 against GRU 256) was a budget or seed effect.
The probe, trainer, freeze, evaluator, comparison and inspection of feature 007 are reused
unchanged, with a two-model profile class swapped in for the duration of each call.
"""
