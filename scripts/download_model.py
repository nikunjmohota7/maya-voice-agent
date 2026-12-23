"""Vercel runs this once per deployment, while building (see vercel.json).
Saves the embedding model inside the app, so callers never wait for the 220 MB download.
Not needed on your computer: knowledge/search.py downloads its own copy there."""
from pathlib import Path

from huggingface_hub import snapshot_download

folder = Path(__file__).parent.parent / "knowledge" / "model" / "bundled"
snapshot_download("Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q", local_dir=folder,
                  revision="faf4aa4225822f3bc6376869cb1164e8e3feedd0",  # the exact version tested locally
                  allow_patterns=["config.json", "tokenizer.json", "tokenizer_config.json",
                                  "special_tokens_map.json", "model_optimized.onnx"])
print("Saved the embedding model in", folder)
