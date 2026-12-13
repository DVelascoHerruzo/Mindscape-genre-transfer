"""The Orchestra GPT (orchestra/) behind the adapter contract.

The pipeline needs its own environment (Demucs, Basic Pitch with onnxruntime, pretty_midi, FluidSynth), so each
job runs server/orchestra_worker.py in that environment as a separate process. Settings (environment variables):

  ORCHESTRA_PYTHON   the orchestra environment's python (made by app/install.ps1)
  ORCHESTRA_HOME     a folder whose work/ holds model.pt; if it has none, site/models/orchestra/model.pt is copied in

FluidSynth must be on PATH (app/start.ps1 adds the copy app/install.ps1 downloads). It only writes toward classical.
"""

import os
import shutil
import subprocess
from pathlib import Path

from .base import Backend

ROOT = Path(__file__).resolve().parents[2]
WORKER = ROOT / "server" / "orchestra_worker.py"
PUBLISHED = ROOT / "site" / "models" / "orchestra" / "model.pt"


class OrchestraBackend(Backend):
    id = "orchestra-gpt"

    def load(self):
        self.python = os.environ.get("ORCHESTRA_PYTHON") or self.settings.get("python")
        home = os.environ.get("ORCHESTRA_HOME") or self.settings.get("home")
        if not self.python or not Path(self.python).exists():
            self.reason = "no orchestra environment (set ORCHESTRA_PYTHON; app/install.ps1 makes one)"
            return
        if not home:
            self.reason = "ORCHESTRA_HOME is not set"
            return
        self.home = Path(home)
        model = self.home / "work" / "model.pt"
        if not model.exists():
            if not PUBLISHED.exists():
                self.reason = f"no model.pt in {model.parent} or {PUBLISHED.parent}"
                return
            model.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(PUBLISHED, model)
        if not shutil.which("fluidsynth"):
            self.reason = "FluidSynth is not on PATH (app/start.ps1 adds it)"
            return
        probe = subprocess.run(
            [self.python, "-c", "import orchestra, demucs, basic_pitch, torch; print('cuda' if torch.cuda.is_available() else 'cpu')"],
            capture_output=True, text=True, cwd=self.home)
        if probe.returncode != 0:
            self.reason = "the orchestra environment is incomplete: " + (probe.stderr.strip().splitlines() or ["?"])[-1]
            return
        self.device = probe.stdout.strip().splitlines()[-1]
        self.detail = "Demucs + Basic Pitch hear the melody, the GPT writes the orchestra, FluidSynth plays it"
        self.ready = True

    def transform(self, input_path, out_dir, target, strength, preset, prompt, seed, progress):
        if target != "classical":
            raise ValueError("The Orchestra GPT only writes toward classical.")
        out_dir = Path(out_dir)
        out = out_dir / "output.wav"
        log = out_dir / "worker.log"
        with open(log, "w", encoding="utf-8") as err:
            proc = subprocess.Popen([self.python, str(WORKER), str(input_path), str(out)], cwd=self.home,
                                    stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", errors="replace")
            for line in proc.stdout:
                if line.startswith("STAGE "):
                    _, fraction, label = line.rstrip("\n").split(" ", 2)
                    progress(label, float(fraction))
                elif line.startswith("DETAIL "):
                    self.detail_last = {"heard": line[7:].strip()}
                elif line.startswith("No melody"):
                    self.detail_last = {"error": line.strip()}
            code = proc.wait()
        if code != 0 or not out.exists():
            tail = [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
            message = (self.detail_last or {}).get("error") or (tail[-1] if tail else f"the orchestra worker exited with {code}")
            raise RuntimeError(message)
        return out
