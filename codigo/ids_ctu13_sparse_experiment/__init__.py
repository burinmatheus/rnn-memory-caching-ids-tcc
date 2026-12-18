"""Feature 010: the sparse-evidence control on CTU-13 (specs/010-ctu13-sparse-evidence).

The windows of feature 009 are rebuilt from a sparse view of every host's history: the host's
own labelled flows (normal, and botnet without C&C) are removed, so context flows and the bot's
C&C flows remain, and the target is appended as the last element. In the ablation view the C&C
flows are removed as well. Everything else (admission, partition, labels, training, metrics,
evaluation) is reused unchanged from features 005-009.
"""
