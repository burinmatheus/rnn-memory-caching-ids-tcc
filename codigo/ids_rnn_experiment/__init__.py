"""Feature 006: simple RNN vs. RNN with Memory Caching on the corrected CSE-CIC-IDS2018.

A separate package (option B, specs/006-rnn-mc-cicids2018/research.md R-01): adapted copies
of the `ids_experiment` modules that hard-wire the GRU/GRU+MC pair, plus the two new models.
Every model-agnostic module (data, sequences, records, protocol, environment, construction,
sequence_report, metrics, checkpoint) is imported from `ids_experiment` unchanged. Nothing in
`ids_experiment` is modified by this feature (FR-501).
"""
