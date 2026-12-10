import unittest

import torch

from vae import losses, networks


def small():
    return networks.StyleVAE(networks.ModelConfig(width=24, content_dim=6, style_dim=5, blocks=1))


class NetworkTest(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(0)
        self.model = small()
        self.x = torch.randn(3, 128, 64)

    def test_shapes(self):
        out = self.model(self.x)
        self.assertEqual(out.recon.shape, self.x.shape)
        self.assertEqual(out.content_mu.shape, (3, 6, 16))
        self.assertEqual(out.style_mu.shape, (3, 5))
        self.assertEqual(out.logits.shape, (3, self.model.cfg.n_genres))

    def test_sampling_is_random_only_when_requested(self):
        a, b = [self.model(self.x, sample=False).recon for _ in range(2)]
        self.assertTrue(torch.equal(a, b))
        a, b = [self.model(self.x, sample=True).recon for _ in range(2)]
        self.assertFalse(torch.equal(a, b))

    def test_decoder_listens_to_style(self):
        content = torch.randn(1, 6, 16)
        a = self.model.decode(content, torch.zeros(1, 5))
        b = self.model.decode(content, torch.ones(1, 5) * 3)
        self.assertGreater(float((a - b).abs().mean().detach()), 1e-3)

    def test_content_ignores_static_eq(self):
        eq = torch.randn(1, 128, 1)
        a, _ = self.model.encode_content(self.x)
        b, _ = self.model.encode_content(self.x + eq)
        self.assertLess(float((a - b).abs().mean().detach()), 1e-3)

    def test_classifier_error_reaches_style_encoder(self):
        out = self.model(self.x)
        torch.nn.functional.cross_entropy(out.logits, torch.tensor([0, 1, 0])).backward()
        self.assertGreater(sum(float(p.grad.abs().sum()) for p in self.model.style_encoder.parameters()), 0)


class LossTest(unittest.TestCase):
    def test_kl_is_zero_for_standard_normal(self):
        self.assertEqual(float(losses.kl(torch.zeros(2, 3), torch.zeros(2, 3))), 0.0)

    def test_kl_for_unit_mean_shift_is_half(self):
        self.assertAlmostEqual(float(losses.kl(torch.ones(2, 3), torch.zeros(2, 3))), 0.5)

    def test_total_is_the_weighted_sum(self):
        torch.manual_seed(0)
        x = torch.randn(2, 128, 32)
        loss = losses.vae_loss(small()(x), x, torch.tensor([0, 1]), beta=0.3, gamma=0.7)
        expected = loss["l1"] + 0.3 * (loss["kl_content"] + loss["kl_style"]) + 0.7 * loss["genre"]
        self.assertAlmostEqual(float(loss["total"].detach()), float(expected.detach()), places=5)

    def test_beta_warms_up_linearly(self):
        self.assertEqual([losses.warmup(s, 100) for s in (0, 50, 100, 500)], [0, 0.5, 1, 1])

    def test_style_can_come_from_another_clip(self):
        torch.manual_seed(0)
        model = small().eval()
        x, other = torch.randn(2, 128, 32), torch.randn(2, 128, 32) + 3
        mixed = model(x, sample=False, style_source=other)
        content, _ = model.encode_content(x)
        style, _ = model.encode_style(other)
        self.assertTrue(torch.allclose(mixed.recon, model.decode(content, style), atol=1e-5))
        self.assertTrue(torch.allclose(mixed.logits, model.classifier(style), atol=1e-5))

    def test_model_can_overfit_one_batch(self):
        torch.manual_seed(0)
        model, x = small(), torch.randn(1, 128, 1).repeat(2, 1, 32) + 0.2 * torch.randn(2, 128, 32)
        opt = torch.optim.Adam(model.parameters(), 3e-3)
        history = []
        for _ in range(150):
            loss = losses.vae_loss(model(x), x, torch.tensor([0, 1]), beta=0.0, gamma=0.0)
            opt.zero_grad()
            loss["total"].backward()
            opt.step()
            history.append(float(loss["l1"].detach()))
        self.assertLess(history[-1], history[0] * 0.5)


if __name__ == "__main__":
    unittest.main()
