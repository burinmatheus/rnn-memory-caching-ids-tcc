"""The states of a loaded GRU or GRU + MC over a probe partition (R-03, R-04).

Both models run their `gru` module once, continuously, over the whole window. The final state is
the output at the window's last position (the `hidden[-1]` the GRU classifies from, and the last
cached state of the GRU + MC); the segment-0 state is the output at the end of the first segment
(the first cached state of the GRU + MC). The model's own logits come from the same pass, so its
Validation PR-AUC can be compared with the one it recorded.
"""

import numpy as np
import torch


def states(model, x, segment_end):
    """`[B, L, F]` -> final states `[B, H]` and segment-0 states `[B, H]`."""
    model.validate_input(x)
    outputs, _ = model.gru(x)
    return outputs[:, -1], outputs[:, segment_end]


def collect(model, loader, device, segment_end):
    """Final states, segment-0 states, the model's logits and the targets, in window order."""
    finals, firsts, logits, targets = [], [], [], []
    model.eval()
    with torch.inference_mode():
        for x, batch_targets in loader:
            x = x.to(device)
            final, first = states(model, x, segment_end)
            finals.append(final.float().cpu())
            firsts.append(first.float().cpu())
            logits.append(model(x).float().cpu())
            targets.append(batch_targets.cpu())
    return (
        torch.cat(finals).numpy(),
        torch.cat(firsts).numpy(),
        torch.cat(logits).numpy().astype(np.float32),
        torch.cat(targets).numpy().astype(np.int8),
    )
