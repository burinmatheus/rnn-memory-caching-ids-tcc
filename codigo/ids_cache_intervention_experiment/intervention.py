"""The cache of a loaded GRU + MC, its readout, and the swaps with the matched pair (R-03, R-04).

`cache_states` and `readout` repeat, in the same order, the operations of
`GRUMemoryCachingClassifier.forward` for the state-key gate (v2), without changing the class:
`readout(model, x, cache_states(model, x))` equals `model(x)` bit for bit (tests). The cache is the
GRU output at every segment endpoint of one continuous pass, the last one being the final state;
the keys are a projection of those states, and the query comes only from the window's last flow.

The swaps exchange states between the two windows of each matched pair inside a batch read in
window order (negative `2p`, positive `2p + 1`, so the partner of row `i` is `i ^ 1`). The keys are
always computed from the states used; the query and the inputs never change.
"""

import math

import torch

from ids_cache_intervention_experiment.config import ARCHITECTURE, PairingMismatch, RecordMismatch


def require_architecture(model):
    if getattr(model, "architecture_version", None) != ARCHITECTURE:
        raise RecordMismatch(f"Feature 016 intervenes only on {ARCHITECTURE}")
    if model.key_source != "memory_state":
        raise RecordMismatch("The cache keys must come from the cached states")


def _endpoints(model, length, device):
    _, ends = model._segment_bounds(length)
    return torch.tensor([end - 1 for end in ends], device=device, dtype=torch.long)


def cache_states(model, x):
    """`[B, L, F]` -> the cached endpoint states `[B, N, H]` (the last one is the final state)."""
    model.validate_input(x)
    outputs, _ = model.gru(x)
    return outputs.index_select(1, _endpoints(model, x.size(1), x.device))


def readout(model, x, states, return_weights=False):
    """Logits `[B]` from the inputs (query) and the given cached states (keys and values)."""
    keys = model.segment_projection(states)
    query = model.query_projection(x[:, -1, :])
    scores = torch.einsum("bg,bng->bn", query, keys) / math.sqrt(model.gate_size)
    weights = torch.softmax(scores, dim=-1)
    context = torch.einsum("bn,bnh->bh", weights, states)
    logits = model.classifier(context).squeeze(-1)
    return (logits, weights) if return_weights else logits


def partners(size, device):
    if size % 2:
        raise PairingMismatch("A batch must hold whole matched pairs")
    return torch.arange(size, device=device) ^ 1


def check_pairs(x, targets):
    """The batch alternates negative and positive, and the pair shares its last flow."""
    if x.size(0) % 2 or targets.size(0) != x.size(0):
        raise PairingMismatch("A batch must hold whole matched pairs")
    expected = torch.arange(x.size(0), device=targets.device) % 2
    if not torch.equal(targets.to(torch.long), expected):
        raise PairingMismatch("The batch does not alternate negative and positive windows")
    last = x[:, -1, :]
    if not torch.equal(last[0::2], last[1::2]):
        raise PairingMismatch("A matched pair does not share its last flow")


def swap(states, condition):
    """The cached states of one condition; `swap_all` takes every state from the pair."""
    partner = states[partners(states.size(0), states.device)]
    if condition == "original":
        return states
    if condition == "swap_all":
        return partner
    swapped = states.clone()
    if condition == "swap_final":
        swapped[:, -1] = partner[:, -1]
    elif condition == "swap_cache":
        swapped[:, :-1] = partner[:, :-1]
    else:
        raise ValueError(f"Unknown condition: {condition!r}")
    return swapped
