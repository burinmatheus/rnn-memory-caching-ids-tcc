"""Feature 011: the optimization-stability control on CTU-13 (specs/011-ctu13-rnn-stability).

The RNN without cache of feature 010 (design 3, the C&C-only view) is trained again with two
stabilized learning rates (`lr3e-4`, `lr1e-4`), everything else unchanged, and compared with the
sealed feature 010 records (RNN and RNN + Memory Caching) without retraining them. The training,
gate metrics, C&C-only tensors and Test evaluator are those of feature 010, imported unchanged;
the single-model freeze, the comparison and the summary are new.
"""
