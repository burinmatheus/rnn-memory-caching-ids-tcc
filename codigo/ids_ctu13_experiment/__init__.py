"""Feature 009: the Memory Caching distance hypothesis of feature 007 on the CTU-13 botnet captures.

A separate package (FR-901: only new files). It admits the 13 labelled bidirectional Argus
NetFlow files of CTU-13 (Garcia et al., Computers & Security 45, 2014), partitions them by
scenario, measures how far the latest C&C flow of a bot lies behind each target and, if the
distances leave room for memory, runs a ceiling test (GRU with L = 1 against long host
histories); GRU vs GRU + Memory Caching only follows an approved gate.
See specs/009-ctu13-botnet-memory/spec.md.
"""
