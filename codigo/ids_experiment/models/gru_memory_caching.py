"""Continuous GRU with an endpoint-cache and contextual gating over segments.

This is the project's adaptation, not a reproduction of the original Memory Caching
mechanism; see contracts/models.md and docs/methodology/memory-caching-adaptation.md
for the exact contract and the differences from the source paper. The GRU runs once,
continuously, over the whole window (no detach or reset at segment boundaries); the
hidden states at each segment's endpoint are cached and combined by softmax attention
between a query built from the final flow and per-segment keys.

Two versioned gates exist and differ only in where the keys come from:

- ``gru_mc_continuous_context_gate_v1``: keys are a projection of each segment's mean
  input features (content-blind with respect to the cached states).
- ``gru_mc_state_key_gate_v2``: keys are a projection of the cached endpoint states
  themselves, so relevance depends on what each memory holds (feature 003).
"""

import math

import torch
from torch import nn

from ids_experiment.models.gru import positive_integer, validate_sequence_input

KEY_SOURCES = {
    "gru_mc_continuous_context_gate_v1": "input_mean",
    "gru_mc_state_key_gate_v2": "memory_state",
}


class GRUMemoryCachingClassifier(nn.Module):
    def __init__(
        self,
        input_size,
        hidden_size=128,
        num_layers=1,
        segment_size=64,
        gate_size=64,
        dropout=0.1,
        architecture_version="gru_mc_continuous_context_gate_v1",
    ):
        super().__init__()
        for name, value in (
            ("input_size", input_size),
            ("hidden_size", hidden_size),
            ("num_layers", num_layers),
            ("segment_size", segment_size),
            ("gate_size", gate_size),
        ):
            positive_integer(value, name)
        if type(dropout) not in (int, float) or not math.isfinite(dropout) or not 0 <= dropout < 1:
            raise ValueError("dropout must be finite and in [0, 1)")
        if architecture_version not in KEY_SOURCES:
            raise ValueError(f"Unknown Memory Caching architecture: {architecture_version!r}")
        self.architecture_version = architecture_version
        self.key_source = KEY_SOURCES[architecture_version]
        self.input_size = input_size
        self.segment_size = segment_size
        self.gate_size = gate_size
        self.gru = nn.GRU(
            input_size,
            hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
            bidirectional=False,
        )
        # No bias in either projection. The query always comes from the final flow (F->G);
        # keys come from segment input means (F->G, v1) or from the cached states (H->G, v2).
        self.query_projection = nn.Linear(input_size, gate_size, bias=False)
        key_input = input_size if self.key_source == "input_mean" else hidden_size
        self.segment_projection = nn.Linear(key_input, gate_size, bias=False)
        self.classifier = nn.Sequential(
            nn.LayerNorm(hidden_size), nn.Dropout(dropout), nn.Linear(hidden_size, 1)
        )

    def validate_input(self, x):
        validate_sequence_input(x, self.input_size, next(self.parameters()).device)

    def _segment_bounds(self, length):
        starts = list(range(0, length, self.segment_size))
        ends = [min(start + self.segment_size, length) for start in starts]
        return starts, ends

    def forward(self, x, return_cache_weights=False):
        """[B,L,F] -> logits [B]; with return_cache_weights=True also weights [B,N].

        N = ceil(L/segment_size). Endpoints are the last index of each segment (the final
        one being the window's own last flow); no pooling ever reaches beyond the window.
        """
        self.validate_input(x)
        outputs, _ = self.gru(x)  # [B,L,H], implicit h0=zeros, one continuous forward pass.
        length = x.size(1)
        starts, ends = self._segment_bounds(length)
        endpoints = torch.tensor([end - 1 for end in ends], device=x.device, dtype=torch.long)
        memory_states = outputs.index_select(1, endpoints)  # [B,N,H]
        if self.key_source == "input_mean":
            summaries = torch.stack(
                [x[:, start:end, :].mean(dim=1) for start, end in zip(starts, ends, strict=True)],
                dim=1,
            )  # [B,N,F], includes the partial final segment when segment_size does not divide L.
            keys = self.segment_projection(summaries)  # [B,N,G]
        else:
            keys = self.segment_projection(memory_states)  # [B,N,G], from the cached states
        query = self.query_projection(x[:, -1, :])  # [B,G]
        scores = torch.einsum("bg,bng->bn", query, keys) / math.sqrt(self.gate_size)
        weights = torch.softmax(scores, dim=-1)  # [B,N], sums to 1 per sample.
        context = torch.einsum("bn,bnh->bh", weights, memory_states)  # [B,H]
        logits = self.classifier(context).squeeze(-1)  # [B]
        if return_cache_weights:
            return logits, weights
        return logits
