"""Feature 015: the interleaved probe, a selective-memory test of the GRU with and without cache.

Each window of the feature 007 probe (L = 256) is interleaved with K - 1 distractor windows of other
pairs of the same partition, each positive or negative with probability 1/2 independently of the
pair, by a seeded permutation that keeps every host's order and puts the pair's target last; a
binary column marks the target host. The GRU and the GRU + MC of feature 007 are trained at
K = 1, 4 and 16 with the feature 013 budget. The trainer, freeze, evaluator, comparison and models
of feature 007 are reused unchanged, with the profile class, the probe loader and the batches
swapped in for the duration of each call; the gate inspection is new.
"""
