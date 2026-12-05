# Architecture

A sanitized map of the personal lab behind this repository. Hostnames, addresses, account names, private paths, and character or media data are omitted on purpose. This is the shape of the system, not a runbook for the private machines.

Written from the lab's internal system map (December 2026). The private map stays private; this document only keeps what is useful to an outside reader.

## Machines

| Node | Hardware | Role |
| --- | --- | --- |
| Mac node | Mac Studio, M5 Max | Control plane. Local MLX models, chat/tool server, self-hosted Gitea, nightly sync, decision log. |
| GPU node | RTX 5080 laptop, 16 GB VRAM | Worker. ComfyUI, Flux LoRA training, optional local voice, heavier inference. |
| Cloud orchestrator | Grok Bot | Coordinates work, writes status, and starts unattended jobs. Does not expose the lab and does not need a copy of the private corpus. |

The Mac node is the single control point: it watches both machines and runs the sync. The GPU node is kept lean — no git server, no scheduler, no always-on control daemons. After a reboot, services are started by hand, except Gitea and the nightly sync.

## Network

```mermaid
flowchart TB
  User[User — laptop or phone]
  Orch[Grok Bot]
  subgraph private [Private network]
    Mac[Mac node]
    GPU[GPU node]
  end
  User -->|LAN or Tailscale| Mac
  User -->|LAN or Tailscale| GPU
  Orch -->|orchestrate over the same private network| Mac
  Mac -->|job and file exchange| GPU
```

- Reachable only on the LAN or over Tailscale.
- No public ports, and no expose-to-the-internet shortcuts.
- Phone access uses the same private network, not a public URL.
- The two nodes can share work folders over the local network when needed; the Mac node may pull from the GPU node during nightly sync, read-only.

## What runs where

### Mac node

- **Chat and tool server** — the daily local assistant: a web UI plus tools (including requests for images). It talks to a local model server, not to the public internet, for inference.
- **MLX model server** — bound locally on the Mac node. The chat server is the only client that needs it.
- **Gitea** — a self-hosted mirror of the lab's repositories. Working folders on the machines remain the source of truth; commits that exist only on the server would be overwritten by the next sync, so edits happen in the working folders.
- **Nightly sync** — once a day the Mac node snapshots those working folders into Gitea. It can also pull a read-only copy of selected GPU-node folders so both sides are versioned from one place.
- **Notes repo** — architecture, decisions, and open questions, recorded as ordinary markdown rather than left in chat.

### GPU node

- **ComfyUI** — image generation for the chat server (a fast general path, and a higher-fidelity path when an identity adapter is involved).
- **LoRA training** — Ostris ai-toolkit, with the [16 GB low-VRAM patch](../patches/ai-toolkit-lowvram/) in this repository.
- **Optional local voice** — a speech service the chat UIs can call when needed; it is not required for the core loop.
- **Heavier local inference** — used for experiments that do not fit the Mac node's daily assistant path.

### Cloud orchestrator

Grok Bot is the remote pair of hands: it can start a job, wait for a completion signal, update the shared notes, and report back. It reaches the lab only through the private network. Long-running work is designed so the orchestrator does not have to sit on a live session the entire time.

## Data flow

```mermaid
flowchart LR
  User[User]
  Chat[Chat and tool server]
  MLX[MLX model server]
  Comfy[ComfyUI]
  Train[LoRA training]
  Memory[Reviewed memory notes]
  Export[Optional official export of a cloud chat]
  Notes[Decisions and system map]
  Gitea[Gitea mirror]
  Sync[Nightly sync]

  User --> Chat
  Chat --> MLX
  Chat -->|image request| Comfy
  Train -->|trained adapter| Comfy
  Export -->|new messages only| Memory
  Memory -->|after review| Chat
  Notes --> Gitea
  Sync --> Gitea
```

Day-to-day use is local: you talk to the chat server, it reasons with a local model, and it can ask the GPU node for an image. Training is a separate unattended job; when it finishes it writes a done or failed signal and, on success, copies the adapter to the image-generation folder.

Learning from a longer-running cloud assistant is deliberate and reviewable. Notes are extracted from a daily pack or from an official export (exports are read, never modified). A human reviews the list, then accepted notes are written into the local store, dated, with newer facts winning when two notes conflict. Nothing is silently scraped into memory.

## Git model

- Working folders on the machines are where changes are made.
- Gitea is a mirror, updated by the nightly sync.
- One control plane: the Mac node runs git hosting and scheduling; the GPU node does not.
- Decisions are append-only. A later decision that replaces an earlier one is a new line, not a quiet edit.
- When several assistants touch the same work, they follow a simple lock-and-commit convention so they do not overwrite each other.

## Automation style

Unattended work is built around a completion signal, not around someone watching a log. A training job, for example, starts, writes a started timestamp, and later writes a done file (and places the adapter) or a failed file (with the tail of the log). That is the same pattern the lab will need over Starlink: start the job, drop the link, check the signal later.

## What this document leaves out

The private lab also contains assistant personas, media, reference images, internal hostnames and addresses, account names, and absolute paths. Those stay off this repository. The public map is enough to understand how the pieces fit and why the 16 GB training patch exists; it is not enough — and not intended — to reconstruct the private systems.
