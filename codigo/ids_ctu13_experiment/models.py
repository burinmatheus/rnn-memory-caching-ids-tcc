"""The four models, built by the feature 005 and 006 factories through the feature 007 dispatcher.

`build(effective, input_size=...)` routes `gru`/`gru_mc` to the feature 005 factory and
`rnn`/`rnn_mc` to the feature 006 one, all imported unchanged.
"""

from ids_probe_experiment.models import build

__all__ = ["build"]
