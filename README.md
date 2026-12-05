# Dragon Lab

I'm a marine engineer. At sea I keep ship engines alive. On land I only started playing with AI in mid-November 2026 — about two weeks ago — and this is what I have built since: a personal lab that will eventually have to tolerate the same kind of isolation. A Mac Studio (M5 Max) runs local MLX models and a chat/tool server. An RTX 5080 laptop with 16 GB of VRAM trains Flux LoRAs overnight and drives ComfyUI. A self-hosted Gitea instance versions every change and syncs nightly. Grok Bot sits on top as the cloud orchestrator, reaching the machines over LAN and Tailscale — no public ports. When I sail again, the whole setup has to keep running unattended over Starlink. That is the stress test this lab is being built for.

This repository is a sanitized showcase of that architecture: the thin chat server, the nightly Gitea sync, the image workflows, the completion-signal pattern, and a practical patch that makes Flux LoRA training fit on a 16 GB card. It is not a dump of the private lab.

## Architecture

```mermaid
flowchart LR
  User[User]
  Orch[Grok Bot<br/>cloud orchestrator]
  subgraph lan [LAN and Tailscale — no public ports]
    subgraph mac [Mac node — M5 Max]
      Chat[Chat and tool server]
      MLX[Local MLX model server]
      Gitea[Self-hosted Gitea]
      Sync[Nightly sync]
      Notes[Decisions and system map]
    end
    subgraph gpu [GPU node — RTX 5080 16GB]
      Comfy[ComfyUI]
      Train[Flux LoRA training]
      TTS[Optional local voice]
    end
  end
  Starlink[Starlink at sea<br/>unattended goal]

  User --> Orch
  User --> Chat
  Orch -->|coordinate, no public exposure| Chat
  Chat --> MLX
  Chat -->|image jobs| Comfy
  Train -->|finished adapters| Comfy
  Sync --> Gitea
  Sync -->|read-only pull| gpu
  Notes --> Gitea
  Starlink -.-> lan
```

Two machines, one control plane. The Mac node is the always-on brain: local models, the chat/tool server, Gitea, and the nightly sync. The GPU node is the worker: image generation, LoRA training, and heavier inference. Grok Bot orchestrates from the cloud, but private data and models stay on the machines. After a reboot, services are started deliberately — only Gitea and the nightly sync come up on their own.

A longer, still-sanitized map lives in [docs/architecture.md](docs/architecture.md).

## Design principles

- **Local-first.** Models, conversation memory, and generated media live on the machines. The cloud orchestrator coordinates work; it does not have to hold the private corpus.
- **Privacy by network shape.** Nothing is published to the internet. Access is LAN or Tailscale only. No public ports, no tunnel-to-the-world shortcuts.
- **Versioned everything.** Working folders stay the source of truth. Gitea is a mirror. Architecture notes and decisions are written down, not left in chat history.
- **Completion-signal automation.** Long jobs are started and left alone. They write a clear done or failed signal (and, on success, drop the artifact where the next tool expects it) so a human or an orchestrator can check later — including over a shipboard link.

## Engineering style

The pieces in this repo are simple on purpose. The style is closer to ship engineering than to a startup demo: small, explicit, and hard to misunderstand later.

- **Minimal logic first.** Build the smallest thing that does the job. Don't add a framework until a real constraint appears.
- **Completion signals, not polling.** A long job writes `DONE.txt` or `FAILED.txt` and then stops. The next check can be hours later, over a poor link.
- **Everything is versioned.** Working folders are the source of truth; Gitea is a nightly mirror. Decisions are written down.
- **LAN and Tailscale only.** No public ports. If it cannot be reached on the private network, it is not exposed.
- **Manual start for non-critical services.** After a reboot, only Gitea and the nightly sync come up on their own. The chat server and image tools wait for a deliberate start.
- **Cheapest check first.** A scheduled check looks at a signal or a timestamp before it opens a log, calls an API, or spends a turn. If nothing changed, it stays silent and exits.

## Repo map

- `docs/architecture.md` — sanitized system map: machines, data flow, git model, and what is intentionally left out.
- `server/` — skeleton of the Mac-node chat/tool server: a thin HTTP front in front of a local MLX model server, bind addresses from the environment.
- `ops/gitea-nightly-sync/` — nightly mirror of working folders into a self-hosted Gitea; one summary line, commit only on change, GPU node pulled read-only.
- `comfyui/workflows/` — API-format image graphs for a fast path, a Flux path, and an optional PuLID reference path (placeholder image, no personal adapters).
- `automation/completion-signal/` — `DONE.txt` / `FAILED.txt` for long jobs, plus a one-shot checker that stays silent when nothing changed.
- `patches/ai-toolkit-lowvram/` — a small Ostris [ai-toolkit](https://github.com/ostris/ai-toolkit) patch, a generic training config, and a script that assembles a local Flux-compatible diffusers folder from weights you already have, so training does not depend on a gated download.

## Experiments and ideas

These are active directions, described at the level I can share publicly. They are designed to be inspectable: the user can see what was learned, from where, and what the system will do with it. Nothing is meant to run as a hidden process.

### 1. Cloud-to-local assistant porting

Take a long-running cloud assistant — its personality, conversational habits, and accumulated notes — and distill that into a local model that keeps working offline. Daily memory notes are reviewed and then written into the local store, so the on-device assistant stays current without a permanent cloud round-trip. The point is continuity: the same working relationship should still be there when the ship is in the middle of the ocean.

### 2. Multi-AI collaboration

Several cloud and local models work on one shared handover document, coordinated by an orchestrator. Each assistant can read the same record of decisions, open questions, and current state, and write back in a predictable format. The handover is the source of truth; the orchestrator stops the usual failure mode of five chats that almost agree and quietly diverge.

### 3. AI Theater

A local web stage where multiple models perform roles under a director agent, while another local model sits in the audience in observer mode and learns from the conversation.

What makes this different is how the actors are built. They are not ad-hoc prompts written per scene. Each actor is defined by a **structured template**: a reusable character spec for personality, speech style, and boundaries. That template can drive different backends (cloud or local), so you can swap or compare actors without rewriting the play. It also gives the observer a consistent schema to learn from, instead of a pile of one-off prompts that cannot be compared.

Pieces are proven first on a single assistant — face consistency with a LoRA, voice, local reasoning — and then fed back into the theater.

## Roadmap

- Finish 16 GB Flux LoRA training, then compare the same prompt with and without the adapter before wiring it into daily image workflows.
- Tighten aesthetic consistency: lock identity and style with LoRAs, hold lighting and framing with fixed prompt templates, and filter obviously bad outputs.
- Advance cloud-to-local porting: reviewed daily memory notes, conflict-resolution by recency, and an assistant that stays useful offline.
- Deepen multi-AI collaboration around one shared handover, with a single orchestrator and clear write rules.
- Grow AI Theater on structured actor templates: director, reusable specs, observer learning, and a feedback loop from the single-assistant experiments (face, voice, reasoning).
- Make the lab runnable unattended over Starlink at sea: start jobs, wait on completion signals, and recover cleanly when the link drops.

## License

MIT. See [LICENSE](LICENSE).

Not a veteran, just curious. Give me more tokens and I'll burn them on even crazier ideas.
