# ComfyUI workflows

API-format graphs used by the chat server to ask the GPU node for an image. ComfyUI itself is not started by these files; it is already running on the private network, and the chat server posts a graph to `/prompt`, then reads `/history` and `/view`.

Two everyday paths, plus an optional identity path:

| File | When | Notes |
| --- | --- | --- |
| `z-image-turbo-txt2img.json` | Fast general images | CyberRealistic Z-Image Turbo, 9 steps |
| `flux-txt2img.json` | Higher-fidelity text-to-image | Fluxed Up 13.1, 20 steps |
| `flux-pulid-reference.json` | Same Flux path, with a face reference | PuLID-Flux, weight 1.0, applied through 85% of the steps so hands and body can still relax at the end |

The sample prompt in every file is a neutral sailboat scene. Replace it (and the seed) when you post the graph.

The PuLID graph expects a file named `PLACEHOLDER_reference_face.png` in ComfyUI's input folder. That name is a placeholder — drop in your own reference image, or change the `LoadImage` node. No reference image is shipped in this repository. Face detection in that graph is set to CPU so it does not fight the GPU during sampling.

No personal LoRA names or trigger words are included. If you train an adapter (see `patches/ai-toolkit-lowvram/`), load it in your own copy of the graph.
