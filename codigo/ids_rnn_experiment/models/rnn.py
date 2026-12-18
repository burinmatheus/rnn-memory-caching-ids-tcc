"""Unidirectional, stateless-per-window binary simple RNN (tanh, no gates) — feature 006.

Same contract and classification head as `ids_experiment.models.gru.GRUClassifier`; only the
recurrence differs (`nn.RNN` with tanh instead of `nn.GRU`). It is the gateless control of
the Memory Caching mechanism (constitution 1.2.0, principle III).
"""

import math

from torch import nn

from ids_experiment.models.gru import positive_integer, validate_sequence_input


class RNNClassifier(nn.Module):
    architecture_version = "rnn_tanh_v1"

    def __init__(self, input_size, hidden_size=128, num_layers=1, dropout=0.1):
        super().__init__()
        for name, value in (
            ("input_size", input_size),
            ("hidden_size", hidden_size),
            ("num_layers", num_layers),
        ):
            positive_integer(value, name)
        if type(dropout) not in (int, float) or not math.isfinite(dropout) or not 0 <= dropout < 1:
            raise ValueError("dropout must be finite and in [0, 1)")
        self.input_size = input_size
        self.rnn = nn.RNN(
            input_size,
            hidden_size,
            num_layers=num_layers,
            nonlinearity="tanh",
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
            bidirectional=False,
        )
        self.classifier = nn.Sequential(
            nn.LayerNorm(hidden_size), nn.Dropout(dropout), nn.Linear(hidden_size, 1)
        )

    def validate_input(self, x):
        validate_sequence_input(x, self.input_size, next(self.parameters()).device)

    def forward(self, x):
        """[B,L,F] -> logits [B]; implicit h0=zeros([K,B,H]) on every invocation."""
        self.validate_input(x)
        _, hidden = self.rnn(x)
        return self.classifier(hidden[-1]).squeeze(-1)
