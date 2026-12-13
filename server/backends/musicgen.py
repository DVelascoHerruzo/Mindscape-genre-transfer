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
        self.model = MusicgenMelodyForConditionalGeneration.from_pretrained(name, dtype=dtype).to(self.device).eval()
        keep_conditioning_on_first_step(self.model)
        # On a small GPU shared with ACE-Step, keep MusicGen in RAM between jobs (moving it takes ~2 s).
        self.offload = self.device == "cuda" and bool(self.settings.get("offload_when_idle", False))
        if self.offload:
            self.model.to("cpu")
            torch.cuda.empty_cache()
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
                                text=[self.caption(target, prompt)], padding=True, return_tensors="pt")
        # The chroma features come out as float32; the model runs in float16 on a GPU.
        inputs = {k: v.to(self.device, dtype=self.model.dtype) if v.is_floating_point() else v.to(self.device)
                  for k, v in inputs.items()}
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
        try:
            if self.offload:
                self.model.to(self.device)
            with torch.no_grad():
                out = self.model.generate(**inputs, do_sample=True, guidance_scale=guidance, max_new_tokens=steps,
                                          logits_processor=[Report()])
            wav = out[0, 0].float().cpu().numpy()
        finally:
            if self.offload:
                self.model.to("cpu")
                torch.cuda.empty_cache()
        return write_wav(Path(out_dir) / "output.wav", wav, self.rate)


def keep_conditioning_on_first_step(model):
    """Work around a transformers bug that makes MusicGen-Melody ignore its text AND melody conditioning.

    MusicGen-Melody puts the conditioning (chroma + text) in front of the decoder input on the first step only,
    and its prepare_inputs_for_generation detects "not the first step" as `past_key_values is not None`.
    Recent generate() passes an empty cache object on the first step too, so the conditioning is never used
    (found on transformers 4.57: the output was bit-identical with a real and an empty melody). Restore it
    when the cache is still empty.
    """
    original = model.prepare_inputs_for_generation

    def prepare(decoder_input_ids, encoder_hidden_states=None, past_key_values=None, **kwargs):
        out = original(decoder_input_ids, encoder_hidden_states=encoder_hidden_states,
                       past_key_values=past_key_values, **kwargs)
        empty = past_key_values is not None and hasattr(past_key_values, "get_seq_length") \
            and past_key_values.get_seq_length() == 0
        if empty and out.get("encoder_hidden_states") is None:
            out["encoder_hidden_states"] = encoder_hidden_states
        return out

    model.prepare_inputs_for_generation = prepare
