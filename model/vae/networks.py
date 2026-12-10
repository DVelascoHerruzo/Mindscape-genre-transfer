"""Content/style VAE on log-mel spectrograms.

                 +-> content encoder -> z_c (a small vector every ~46 ms) -+
    mel (128,T) -+                                                         +-> decoder -> mel
                 +-> style encoder ---> z_s (one vector per window) -------+
                                         |
                                         +-> genre classifier (training only)

The content encoder has its static tone colour removed (mean subtraction and
instance norm). The decoder gets that colour back only from z_s, through FiLM.
"""

from dataclasses import dataclass
from typing import NamedTuple

import torch
from torch import nn
from torch.nn import functional as F

from .config import GENRES, N_MELS


@dataclass
class ModelConfig:
    width: int = 256
    content_dim: int = 32
    style_dim: int = 32
    blocks: int = 2  # residual blocks at each time scale
    n_genres: int = len(GENRES)


class Output(NamedTuple):
    recon: torch.Tensor
    content_mu: torch.Tensor
    content_logvar: torch.Tensor
    style_mu: torch.Tensor
    style_logvar: torch.Tensor
    logits: torch.Tensor


class ResBlock(nn.Module):
    def __init__(self, width, dilation=1, instance_norm=False):
        super().__init__()
        self.norm = nn.InstanceNorm1d(width) if instance_norm else nn.Identity()
        self.conv1 = nn.Conv1d(width, width, 5, padding=2 * dilation, dilation=dilation)
        self.conv2 = nn.Conv1d(width, width, 3, padding=1)

    def forward(self, x):
        return x + self.conv2(F.gelu(self.conv1(F.gelu(self.norm(x)))))


class FiLMBlock(nn.Module):
    """Residual block whose per-channel gain and offset are chosen by the style."""

    def __init__(self, width, style_dim, dilation=1):
        super().__init__()
        self.norm = nn.InstanceNorm1d(width)
        self.film = nn.Linear(style_dim, 2 * width)
        self.conv1 = nn.Conv1d(width, width, 5, padding=2 * dilation, dilation=dilation)
        self.conv2 = nn.Conv1d(width, width, 3, padding=1)

    def forward(self, x, style):
        gain, offset = self.film(style)[:, :, None].chunk(2, dim=1)
        h = self.norm(x) * (1 + gain) + offset
        return x + self.conv2(F.gelu(self.conv1(F.gelu(h))))


class ContentEncoder(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        w, layers = cfg.width, [nn.Conv1d(N_MELS, cfg.width, 5, padding=2)]
        for _ in range(2):  # two halvings: 86 -> 21.5 frames per second
            layers += [ResBlock(w, 3**i, instance_norm=True) for i in range(cfg.blocks)]
            layers.append(nn.Conv1d(w, w, 4, stride=2, padding=1))
        layers += [ResBlock(w, instance_norm=True), nn.Conv1d(w, 2 * cfg.content_dim, 1)]
        self.net = nn.Sequential(*layers)

    def forward(self, x):
        mu, logvar = self.net(x - x.mean(dim=2, keepdim=True)).chunk(2, dim=1)
        return mu, logvar.clamp(-8, 4)


class StyleEncoder(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        w = cfg.width // 2
        self.net = nn.Sequential(
            nn.Conv1d(N_MELS, w, 5, padding=2),
            ResBlock(w),
            nn.Conv1d(w, w, 4, stride=2, padding=1),
            ResBlock(w),
            nn.Conv1d(w, w, 4, stride=2, padding=1),
            ResBlock(w),
        )
        self.head = nn.Linear(2 * w, 2 * cfg.style_dim)

    def forward(self, x):
        h = self.net(x)
        # Pooling over time throws away *when* things happen and keeps *how* they sound.
        mu, logvar = self.head(torch.cat([h.mean(2), h.std(2)], dim=1)).chunk(2, dim=1)
        return mu, logvar.clamp(-8, 4)


class Decoder(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        w = cfg.width
        self.start = nn.Conv1d(cfg.content_dim, w, 3, padding=1)
        self.stages = nn.ModuleList(
            nn.ModuleList(FiLMBlock(w, cfg.style_dim, 3**i) for i in range(cfg.blocks)) for _ in range(3)
        )
        self.ups = nn.ModuleList(nn.Conv1d(w, w, 5, padding=2) for _ in range(2))
        self.style_bias = nn.Linear(cfg.style_dim, N_MELS)  # overall tone colour
        self.end = nn.Conv1d(w, N_MELS, 5, padding=2)

    def forward(self, content, style):
        x = self.start(content)
        for i, stage in enumerate(self.stages):
            if i:
                x = self.ups[i - 1](F.interpolate(x, scale_factor=2, mode="nearest"))
            for block in stage:
                x = block(x, style)
        return self.end(x) + self.style_bias(style)[:, :, None]


class StyleVAE(nn.Module):
    def __init__(self, cfg=None):
        super().__init__()
        self.cfg = cfg or ModelConfig()
        self.content_encoder = ContentEncoder(self.cfg)
        self.style_encoder = StyleEncoder(self.cfg)
        self.decoder = Decoder(self.cfg)
        self.classifier = nn.Linear(self.cfg.style_dim, self.cfg.n_genres)

    def encode_content(self, x):
        return self.content_encoder(x)

    def encode_style(self, x):
        return self.style_encoder(x)

    def decode(self, content, style):
        return self.decoder(content, style)

    def forward(self, x, sample=True, style_source=None):
        """Content from x; style from style_source (default x)."""
        c_mu, c_logvar = self.encode_content(x)
        s_mu, s_logvar = self.encode_style(x if style_source is None else style_source)
        c, s = c_mu, s_mu
        if sample:
            c = c + torch.randn_like(c) * (0.5 * c_logvar).exp()
            s = s + torch.randn_like(s) * (0.5 * s_logvar).exp()
        return Output(self.decode(c, s), c_mu, c_logvar, s_mu, s_logvar, self.classifier(s))
