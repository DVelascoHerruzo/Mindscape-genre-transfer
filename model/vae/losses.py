"""The three losses: rebuild it, stay smooth, style must contain genre."""

from torch.nn import functional as F


def kl(mu, logvar):
    """Distance from N(0, 1), averaged per latent number so beta survives a change of latent size."""
    return 0.5 * (mu.pow(2) + logvar.exp() - 1 - logvar).mean()


def warmup(step, steps):
    """Fade KL in, so the encoder learns to carry information before it gets squeezed."""
    return min(1.0, step / steps) if steps else 1.0


def vae_loss(out, x, genre, beta, gamma):
    parts = {
        "l1": F.l1_loss(out.recon, x),  # output error, not weight regularisation
        "kl_content": kl(out.content_mu, out.content_logvar),
        "kl_style": kl(out.style_mu, out.style_logvar),
        "genre": F.cross_entropy(out.logits, genre),
    }
    parts["total"] = parts["l1"] + beta * (parts["kl_content"] + parts["kl_style"]) + gamma * parts["genre"]
    return parts
