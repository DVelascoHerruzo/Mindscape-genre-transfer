/* Single source of truth for genres, methods, strength presets, captions and the Hugging Face routes (docs/CONSTITUTION.md §3).
   Everything after "window.MS_CONFIG =" must stay strict JSON: server/app.py and
   scripts/check_site.py parse this file. No comments, single quotes or trailing commas inside. */
window.MS_CONFIG = {
  "version": 2,
  "repo": "https://github.com/DVelascoHerruzo/Mindscape-genre-transfer",
  "colab": "https://colab.research.google.com/github/DVelascoHerruzo/Mindscape-genre-transfer/blob/prod/server/colab/Mindscape_model_server.ipynb",
  "limits": { "max_seconds": 30, "max_mb": 20 },
  "original": { "label": "Original", "palette": "green", "accent": "#2ee59d" },
  "genres": [
    { "id": "classical", "label": "Classical", "palette": "mono", "accent": "#f2f2f2", "keywords": ["classical", "orchestra", "orchestral", "string", "strings", "quartet", "piano", "baroque", "symphony", "chamber"] },
    { "id": "jazz", "label": "Jazz", "palette": "jazz", "accent": "#ffc247", "keywords": ["jazz", "swing", "bebop", "sax", "saxophone", "big band", "lounge", "blues"] },
    { "id": "metal", "label": "Metal", "palette": "metal", "accent": "#ff3b3b", "keywords": ["metal", "heavy", "distorted", "distortion", "guitar", "rock", "thrash", "shred"] },
    { "id": "pop", "label": "Pop", "palette": "pop", "accent": "#ff5fae", "keywords": ["pop", "radio", "catchy", "synth", "dance", "upbeat", "chart"] }
  ],
  "captions": {
    "classical": "classical music, orchestral strings and piano, concert hall, no drums",
    "jazz": "jazz, swing feel, saxophone, upright bass, piano comping, brushed drums",
    "metal": "heavy metal, distorted electric guitars, fast double kick drums, aggressive",
    "pop": "modern pop, catchy, punchy drums, bright synths and bass, polished production"
  },
  "hf": {
    "client": "https://cdn.jsdelivr.net/npm/@gradio/client@2.9.0/dist/browser.js",
    "tokens": "https://huggingface.co/settings/tokens",
    "models": {
      "ace-step-lora": {
        "space": "ACE-Music/Ace-Step-v1.5",
        "endpoint": "/generation_wrapper",
        "dit": "acestep-v15-turbo",
        "steps": 8,
        "instruction": "Generate audio semantic tokens based on the given conditions:",
        "short": "ACE-Step base",
        "expect_seconds": 90,
        "note": "the base ACE-Step 1.5 turbo model, without the team's LoRA"
      },
      "musicgen": {
        "space": "facebook/MusicGen",
        "endpoint": "/predict_batched",
        "seconds": 15,
        "short": "MusicGen",
        "expect_seconds": 60,
        "note": "musicgen-stereo-melody on the first 15 s, guidance fixed at 3.0 (the strength setting has no effect there)"
      }
    }
  },
  "presets": [
    { "id": "subtle", "label": "Subtle", "strength": 0.4 },
    { "id": "balanced", "label": "Balanced", "strength": 0.7 },
    { "id": "bold", "label": "Bold", "strength": 1.0 }
  ],
  "methods": [
    {
      "id": "vae",
      "label": "Mindscape VAE",
      "short": "VAE",
      "kind": "model",
      "tagline": "Our content/style VAE, trained from scratch",
      "runs": ["browser", "server", "gallery"],
      "params": { "subtle": { "style_mix": 0.4 }, "balanced": { "style_mix": 0.7 }, "bold": { "style_mix": 1.0 } }
    },
    {
      "id": "ace-step-lora",
      "label": "ACE-Step 1.5 + LoRA",
      "short": "ACE-Step",
      "kind": "model",
      "tagline": "Latent diffusion transformer, fine-tuned with genre LoRAs",
      "runs": ["hf", "server", "gallery"],
      "params": { "subtle": { "audio_cover_strength": 0.6 }, "balanced": { "audio_cover_strength": 0.4 }, "bold": { "audio_cover_strength": 0.2 } }
    },
    {
      "id": "musicgen",
      "label": "MusicGen",
      "short": "MusicGen",
      "kind": "model",
      "tagline": "Autoregressive transformer with melody conditioning",
      "runs": ["hf", "server", "gallery"],
      "params": { "subtle": { "guidance_scale": 2.0 }, "balanced": { "guidance_scale": 3.0 }, "bold": { "guidance_scale": 4.5 } }
    },
    {
      "id": "midi",
      "label": "MIDI baseline",
      "short": "MIDI",
      "kind": "baseline",
      "tagline": "Transcribe, re-arrange, re-render (pretrained parts, not trained by us)",
      "runs": ["browser"],
      "params": { "subtle": { "recipe": "subtle" }, "balanced": { "recipe": "balanced" }, "bold": { "recipe": "bold" } }
    }
  ]
};
