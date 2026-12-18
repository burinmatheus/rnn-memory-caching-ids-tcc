"""Feature 007: planted long-range dependency probe over real CSE-CIC-IDS2018 traffic.

Pairs of windows of real benign destination-host history that differ only in a planted
trigger at the first position; the label depends only on the trigger, L - 1 flows before
the target. GRU, GRU+MC, RNN and RNN+MC are trained under identical controls to measure the
largest distance each cell learns. See specs/007-planted-dependency-probe/spec.md.

The package only adds files: the factories, the epoch step, checkpoints, records, metrics,
the context store and the benchmark of features 005/006 are imported unchanged (plan R-01).
"""
