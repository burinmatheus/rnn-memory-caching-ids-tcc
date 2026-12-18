"""Feature 008: the Memory Caching distance hypothesis of feature 007 on the Unraveled APT dataset.

A separate package (FR-701: only new files). It admits the Unraveled network flows (NFStream,
Myneni et al., Computer Networks 227, 2023), runs a ceiling test (GRU with L = 1 against long
host histories) and, only if the pre-registered gate passes, GRU vs GRU + Memory Caching.
See specs/008-unraveled-apt-validation/spec.md.
"""
