"""Feature 018: the recipe control of the RNN + Memory Caching on CTU-13 (specs/018-ctu13-mc-recipe-control).

The RNN + Memory Caching of feature 010 (design 3, the C&C-only view) is trained with the two
learning rates of feature 011 (`lr3e-4`, `lr1e-4`), everything else unchanged, and paired by
recipe, L and seed with the sealed feature 011 RNN of the same recipe, so the cache is the only
difference. The training, gate metrics, C&C-only tensors and Test evaluator are those of feature
010, and the feature 010 pins and per-run summary helpers those of feature 011, all imported
unchanged; the single-RNN+MC profile class and freeze, the comparison and the summary are new.
"""
