"""What the VAE has to beat without any learning."""


def eq_match(mel, target_mean, target_std, strength):
    mean, std = mel.mean(1, keepdim=True), mel.std(1, keepdim=True).clamp_min(1e-4)
    matched = (mel - mean) / std * target_std[:, None] + target_mean[:, None]
    return (1 - strength) * mel + strength * matched
