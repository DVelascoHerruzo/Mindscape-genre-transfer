# Vendored BigVGAN v2 (inference only)

From https://github.com/NVIDIA/BigVGAN at commit `7d2b454564a6c7d014227f635b7423881f14bdac`,
MIT licence (`LICENSE`, plus `incl_licenses/` for the code it adapts).

Only what inference needs is copied: `bigvgan.py`, `activations.py`, `env.py` and
`alias_free_activation/torch/`. The CUDA kernel, training code and `meldataset.py` are left out.

Changes from upstream (imports only, so it works as a package without librosa):
- absolute imports made relative (`from . import activations`, `from .env import AttrDict`, ...);
- `from utils import init_weights, get_padding` -> `from ._utils import ...` (`_utils.py` holds
  those two functions, copied verbatim).

Weights are not here: `python -m vae.vocoder --download` fetches them into `data/models/`.
