"""ACE-Step 1.5 *Cover* + genre LoRA (MIT) behind the adapter contract.

Written against the ACE-Step 1.5 Python API as documented in its repository (docs/en/INFERENCE.md,
acestep/core/generation/handler/lora_manager.py), checked on 2026-12-10:

    dit = AceStepHandler(); dit.initialize_service(project_root, config_path, device, offload_to_cpu, quantization=None)
    dit.add_lora(path, adapter_name) / set_active_lora_adapter / set_lora_scale / set_use_lora
    generate_music(dit, llm, GenerationParams(task_type="cover", src_audio, caption, audio_cover_strength, ...),
                   GenerationConfig(batch_size=1, ...), save_dir) -> result.audios[0]["path"]

The LM planner is skipped for cover, so it is not initialised unless presets.yaml says init_llm: true.
LoRA adapters are PEFT folders (adapter_config.json + adapter_model.safetensors), one per target
genre or one shared adapter; quantisation must stay off when a LoRA is used.
NOT TESTED on a GPU by the site's author: run server/colab/Mindscape_model_server.ipynb to test it.
"""

import os
import sys
from pathlib import Path

from .base import Backend


class AceStepBackend(Backend):
    id = "ace-step-lora"

    def load(self):
        root = Path(os.environ.get("ACESTEP_ROOT") or self.settings.get("project_root", "ACE-Step-1.5")).resolve()
        if not root.exists():
            self.reason = f"ACE-Step 1.5 not found at {root} (set ACESTEP_ROOT or presets.yaml project_root)"
            return
        sys.path.insert(0, str(root))
        import torch
        from acestep.handler import AceStepHandler
        from acestep.inference import GenerationConfig, GenerationParams, generate_music
        from acestep.llm_inference import LLMHandler

        if not torch.cuda.is_available():
            self.reason = "ACE-Step needs a CUDA GPU"
            return
        self.device = "cuda"
        self.dit = AceStepHandler()
        message, ok = self.dit.initialize_service(
            project_root=str(root),
            config_path=self.settings.get("config_path", "acestep-v15-turbo"),
            device="cuda",
            offload_to_cpu=bool(self.settings.get("offload_to_cpu", True)),
            quantization=None,  # LoRA loading is not supported on quantised models
        )
        if not ok:
            self.reason = f"initialize_service failed: {message}"
            return
        self.llm = LLMHandler()
        if self.settings.get("init_llm"):
            self.llm.initialize(checkpoint_dir=str(root / "checkpoints"),
                                lm_model_path=self.settings.get("lm_model_path", "acestep-5Hz-lm-0.6B"),
                                backend="pt", device="cuda")
        self.api = (GenerationParams, GenerationConfig, generate_music)
        self.loaded = {}
        lora = self.settings.get("lora") or {}
        self.lora_paths = {k: v for k, v in (lora.get("paths") or {}).items() if v}
        self.lora_scale = float(lora.get("scale", 1.0))
        found = [g for g, p in self.lora_paths.items() if Path(p).exists()]
        missing = [g for g, p in self.lora_paths.items() if not Path(p).exists()]
        self.detail = (f"LoRA for: {', '.join(found)}" if found else "no LoRA paths set: prompt-only Cover") + \
                      (f"; missing: {', '.join(missing)}" if missing else "")
        self.ready = True

    def _use_lora(self, target):
        path = self.lora_paths.get(target) or self.lora_paths.get("all")
        if not path or not Path(path).exists():
            self.dit.set_use_lora(False)
            return None
        name = target if target in self.lora_paths else "all"
        if name not in self.loaded:
            message = self.dit.add_lora(str(path), adapter_name=name)
            if not str(message).startswith("✅"):
                raise RuntimeError(f"could not load LoRA {path}: {message}")
            self.loaded[name] = path
        self.dit.set_active_lora_adapter(name)
        self.dit.set_lora_scale(name, self.lora_scale)
        self.dit.set_use_lora(True)
        return name

    def transform(self, input_path, out_dir, target, strength, preset, prompt, seed, progress):
        GenerationParams, GenerationConfig, generate_music = self.api
        cover = float(self.param(preset, "audio_cover_strength")) if preset else 1.0 - 0.8 * float(strength)
        progress("Loading LoRA", 0.05)
        adapter = self._use_lora(target)
        params = GenerationParams(
            task_type="cover",
            src_audio=str(input_path),
            caption=self.caption(target, prompt),
            audio_cover_strength=cover,
            duration=float(min(self.settings.get("seconds", 30), self.config["limits"]["max_seconds"])),
            inference_steps=int(self.settings.get("inference_steps", 8)),
            shift=float(self.settings.get("shift", 3.0)),
            seed=int(seed) if seed is not None else -1,
            thinking=False,
        )
        config = GenerationConfig(batch_size=1, use_random_seed=seed is None, audio_format="wav")

        def report(value=None, *args, **kwargs):  # tolerant of gradio-style progress(fraction, desc=...)
            try:
                progress("Generating", float(value))
            except (TypeError, ValueError):
                pass

        progress("Generating", 0.1)
        result = generate_music(self.dit, self.llm, params, config, save_dir=str(out_dir), progress=report)
        if not result.success:
            raise RuntimeError(result.error or result.status_message)
        path = Path(result.audios[0]["path"])
        self.detail_last = {"adapter": adapter, "audio_cover_strength": cover}
        return path
