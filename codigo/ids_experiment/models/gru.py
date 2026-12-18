"""Unidirectional, stateless-per-window binary GRU baseline."""

import math

import torch
from torch import nn


def positive_integer(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer")


def validate_sequence_input(x, input_size, device):
    """Shared [B,L,F] contract for the baseline and the Memory Caching adaptation."""
    if not isinstance(x, torch.Tensor) or x.ndim != 3:
        raise ValueError("Input must be a tensor [B,L,F]")
    if min(x.shape) < 1 or x.shape[-1] != input_size:
        raise ValueError("Input dimensions must be positive and match input_size")
    if x.dtype != torch.float32 or x.device != device:
        raise ValueError("Input must be float32 on the model device")
    if not torch.isfinite(x).all():
        raise ValueError("Input features must be finite")


class GRUClassifier(nn.Module):
    architecture_version = "gru_v1"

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
        self.gru = nn.GRU(
            input_size,
            hidden_size,
            num_layers=num_layers,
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
        _, hidden = self.gru(x)
        return self.classifier(hidden[-1]).squeeze(-1)
