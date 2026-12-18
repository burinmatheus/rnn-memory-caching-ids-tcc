"""Feature 017: a linear probe of the final state of the feature 013 GRU and GRU + MC.

No model is trained. For the 24 sealed `gru` and `gru_mc` checkpoints of feature 013 (L = 1024 and
4096, seeds 42-47), the GRU output at the window's last position (the final state) and at the end of
segment 0 is extracted for the feature 007 probe Train and Validation. A standardized logistic
regression fitted on the Train measures, in Validation PR-AUC, how much of the trigger each state
carries. The paired bootstrap of GRU − GRU + MC by seed decides whether the cache substitutes the
memory of the state (spec, Hypothesis handling).
"""
