# Low-VRAM Flux LoRA training on 16 GB

Ostris [ai-toolkit](https://github.com/ostris/ai-toolkit) can train Flux LoRAs, but the default path assumes more memory than a 16 GB laptop GPU has. On a 16 GB RTX 5080 the process ran out of memory twice: once while moving the quantized transformer onto the GPU too early, and once while caching text embeddings in batches of 16.

This folder is the workaround that made training fit.

## What the patch changes

`ai-toolkit-lowvram.patch` is a small, two-file diff against ai-toolkit:

1. **Keep the Flux transformer on CPU while `low_vram` is set.** After quantization, the stock code moves the transformer to the GPU immediately. On 16 GB that collides with the text encoders still sitting in memory. The patch skips that move; later, once text embeddings are cached and T5 has been evicted, the accelerator places the transformer on the GPU.
2. **Cache text embeddings one prompt at a time.** `TEXT_EMBED_CACHE_BATCH` is reduced from 16 to 1. Combined with `cache_text_embeddings: true` in the job config, this is the difference between a cache pass that fits and one that does not.

The intended companion settings in the job config are `low_vram: true`, `quantize: true`, `qtype: "qfloat8"`, `quantize_te: true`, `cache_text_embeddings: true`, `cache_latents_to_disk: true`, `batch_size: 1`, and `gradient_checkpointing: true`. See `example.yaml`.

## Apply the patch

From a clean ai-toolkit checkout (tested against a late-2026 tree; the hunks are small and should re-apply or be easy to port):

```bash
cd /path/to/ai-toolkit
git apply /path/to/ai-toolkit-lowvram.patch
```

If you already have a working tree, `git apply --check` first. The comments in the diff are marked `[lowvram patch]` so you can find them later.

## Local base-model assembly

Flux training usually wants a diffusers-format folder. If you already have ComfyUI (or similar) weights on disk, you do not need to pull a gated base model from the internet. `build_base.py` assembles that folder locally:

- transformer from a Flux-compatible diffusion checkpoint (the lab uses a local Fluxed Up 13.1 fp8 file, cast to bfloat16)
- VAE from a local AutoencoderKL weight file (`ae.safetensors` or equivalent)
- T5-XXL from a local fp8 text-encoder weight file
- CLIP-L and the tokenizers from the public `openai/clip-vit-large-patch14` and T5 tokenizer configs

Point it at your own files:

```bash
python build_base.py \
  --models-root /path/to/ComfyUI/models \
  --output /path/to/lora-job/base \
  --transformer diffusion_models/flux_transformer.safetensors \
  --vae vae/ae.safetensors \
  --t5 text_encoders/t5xxl_fp8_e4m3fn.safetensors
```

`--output/transformer` and `--output/tokenizer_2` must already contain a valid diffusers / T5 config (copy them from any Flux diffusers tree). The script writes `transformer`, `vae`, `text_encoder`, and `text_encoder_2` under `--output`. Run it on the GPU node; it is memory-heavy, but it does not need the training patch.

## Example job and unattended run

- `example.yaml` is a generic ai-toolkit job: rank 16, 1800 steps, 512/768, qfloat8, low VRAM, cached latents and text embeddings, sampling disabled. Replace the placeholder `my_subject`, and point `folder_path`, `training_folder`, and `name_or_path` at your dataset, output, and assembled base folder.
- `run_train.ps1` starts training offline, logs to a file, and writes `DONE.txt` (copying the finished adapter into a ComfyUI `loras` folder if you set one) or `FAILED.txt` with the tail of the log. That completion signal is how the job can be left overnight or checked later over a poor link.
- `setup_env.ps1` shows the Python 3.12 / PyTorch CUDA environment used on the GPU node. Adjust the toolkit path and CUDA wheel for your machine.

No datasets, captions, or weight files are included here. Bring your own images and captions.

## Limits

This patch is about fitting the **training** pass on 16 GB. It does not change model quality by itself. Identity and style still come from the dataset, the trigger word, and the rank/step choices. On a 16 GB card, keep batch size at 1 and leave sampling off during the run.
