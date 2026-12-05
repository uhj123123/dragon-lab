# -*- coding: utf-8 -*-
"""Assemble a diffusers-format Flux base folder from local ComfyUI-style weights.

This avoids depending on a gated remote model. You provide:

  * a Flux-compatible transformer checkpoint
  * a VAE weight file
  * a T5-XXL encoder weight file
  * an output folder that already has `transformer/config.json` and a T5
    tokenizer tree under `tokenizer_2/`

CLIP-L is loaded from the public openai/clip-vit-large-patch14 repo.
"""
from __future__ import annotations

import argparse
import gc
from pathlib import Path

import torch
from safetensors import safe_open
from safetensors.torch import load_file


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models-root", type=Path, required=True,
                   help="Root of a ComfyUI models directory")
    p.add_argument("--output", type=Path, required=True,
                   help="Destination diffusers folder (must already contain transformer config and tokenizer_2)")
    p.add_argument("--transformer", type=Path, required=True,
                   help="Transformer checkpoint, relative to --models-root or absolute")
    p.add_argument("--vae", type=Path, required=True,
                   help="VAE weight file, relative to --models-root or absolute")
    p.add_argument("--t5", type=Path, required=True,
                   help="T5-XXL weight file, relative to --models-root or absolute")
    return p.parse_args()


def resolve(root: Path, value: Path) -> Path:
    return value if value.is_absolute() else (root / value)


def main() -> None:
    args = parse_args()
    models = args.models_root
    base = args.output
    transformer_path = resolve(models, args.transformer)
    vae_path = resolve(models, args.vae)
    t5_path = resolve(models, args.t5)

    from diffusers import FluxTransformer2DModel, AutoencoderKL
    from diffusers.loaders.single_file_utils import convert_flux_transformer_checkpoint_to_diffusers

    print("transformer: load", flush=True)
    sd = {}
    with safe_open(str(transformer_path), "pt") as f:
        for k in f.keys():
            name = (
                k.replace("model.diffusion_model.", "")
                .replace("query_norm.weight", "query_norm.scale")
                .replace("key_norm.weight", "key_norm.scale")
            )
            sd[name] = f.get_tensor(k).to(torch.bfloat16)
    conv = convert_flux_transformer_checkpoint_to_diffusers(
        sd, num_layers=19, num_single_layers=38, inner_dim=3072, mlp_ratio=4.0
    )
    del sd
    gc.collect()
    cfg = FluxTransformer2DModel.load_config(str(base / "transformer"))
    with torch.device("meta"):
        tr = FluxTransformer2DModel.from_config(cfg)
    res = tr.load_state_dict(conv, strict=False, assign=True)
    print("missing", res.missing_keys[:5], "unexpected", res.unexpected_keys[:5], flush=True)
    assert not res.missing_keys and not res.unexpected_keys
    tr.to(torch.bfloat16).save_pretrained(str(base / "transformer"), max_shard_size="6GB")
    del tr, conv
    gc.collect()

    print("vae", flush=True)
    vae = AutoencoderKL.from_single_file(
        str(vae_path), config=str(base / "vae"), torch_dtype=torch.bfloat16
    )
    vae.save_pretrained(str(base / "vae"))
    del vae

    print("clip", flush=True)
    from transformers import CLIPTextModel, T5Config, T5EncoderModel
    CLIPTextModel.from_pretrained(
        "openai/clip-vit-large-patch14", torch_dtype=torch.bfloat16
    ).save_pretrained(str(base / "text_encoder"))

    print("t5", flush=True)
    tc = T5Config.from_pretrained(str(base / "tokenizer_2"))
    with torch.device("meta"):
        t5 = T5EncoderModel(tc)
    w = {k: v.to(torch.bfloat16) for k, v in load_file(str(t5_path)).items()}
    w.setdefault("encoder.embed_tokens.weight", w.get("shared.weight"))
    r = t5.load_state_dict(w, strict=False, assign=True)
    print("t5 missing", r.missing_keys[:5], "unexpected", r.unexpected_keys[:5], flush=True)
    t5.save_pretrained(str(base / "text_encoder_2"), max_shard_size="5GB")
    print("BASE_DONE", flush=True)


if __name__ == "__main__":
    main()
