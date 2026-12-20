# Project Instructions

- All tracked source code, comments, docstrings, documentation, examples, and configuration text must be written in English.
- Keep project documentation in `docs/`. The only public instruction file in the repository root is this `AGENTS.md`.
- Read `docs/README.md` first, then consult the relevant architecture, Python, or deployment document before making related changes.
- Read [`AGENTS.custom.md`](AGENTS.custom.md) when present and use only its recorded Python invocation and project environment. If it is absent or unusable, resolve the local setup before running Python; do not guess another interpreter or create extra environments. The file is local-only, ignored by Git, and must never be committed or copied into public documentation.
- Keep workstation-specific paths and environment instructions out of tracked files.

- Argo CD, Helm, and OpenTelemetry are the selected deployment and observability foundations; details and remaining decisions are in `docs/`.
- Documentation describes the intended design. Do not imply that code, services, or infrastructure exist until implemented and verified.
