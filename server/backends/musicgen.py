"""MusicGen-Melody (Meta; code MIT, weights CC BY-NC 4.0) behind the adapter contract.

The upload's chromagram conditions the melody and the genre caption sets the style, so the
output re-plays the tune in the target genre. Strength sets classifier-free guidance
(config.js: musicgen.params.<preset>.guidance_scale). Output is 32 kHz mono.
"""

from pathlib import Path

from .base import Backend, read_mono, write_wav


class MusicGenBackend(Backend):
    id = "musicgen"

    def load(self):
        import torch
        from transformers import AutoProcessor, LogitsProcessor, MusicgenMelodyForConditionalGeneration

        name = self.settings.get("model", "facebook/musicgen-melody")
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.processor = AutoProcessor.from_pretrained(name)
        self.model = MusicgenMelodyForConditionalGeneration.from_pretrained(name, torch_dtype=dtype).to(self.device).eval()
        self.torch, self.LogitsProcessor = torch, LogitsProcessor
        self.rate = self.model.config.audio_encoder.sampling_rate
        self.frame_rate = self.model.config.audio_encoder.frame_rate
        self.detail = name + ("" if self.device == "cuda" else " (CPU: expect several minutes per clip)")
        self.ready = True

    def transform(self, input_path, out_dir, target, strength, preset, prompt, seed, progress):
        torch = self.torch
        seconds = min(float(self.settings.get("seconds", 30)), self.config["limits"]["max_seconds"])
        guidance = float(self.param(preset, "guidance_scale")) if preset else 1.0 + 3.5 * float(strength)
        melody = read_mono(input_path, self.processor.feature_extractor.sampling_rate, seconds)
        inputs = self.processor(audio=melody, sampling_rate=self.processor.feature_extractor.sampling_rate,
                                text=[self.caption(target, prompt)], padding=True, return_tensors="pt").to(self.device)
        steps = int(seconds * self.frame_rate)

        class Report(self.LogitsProcessor):
            """Counts decoding steps to report progress (generate has no progress callback)."""

            def __init__(self):
                self.n = 0

            def __call__(self, input_ids, scores):
                self.n += 1
                if self.n % 25 == 0:
                    progress("Generating", min(0.98, self.n / steps))  # one call per step (all codebooks at once)
                return scores

        if seed is not None:
            torch.manual_seed(int(seed))
        progress("Generating", 0.0)
        with torch.no_grad():
            out = self.model.generate(**inputs, do_sample=True, guidance_scale=guidance, max_new_tokens=steps,
                                      logits_processor=[Report()])
        wav = out[0, 0].float().cpu().numpy()
        return write_wav(Path(out_dir) / "output.wav", wav, self.rate)
