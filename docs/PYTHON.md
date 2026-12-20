# Python Development

## Scope

This document defines public Python coding, packaging, and runtime policies. Workstation-specific interpreter activation and local paths are intentionally excluded from the public repository; see the ignored local instructions when working on the configured workstation.

## Runtime Consistency

- Read the ignored `AGENTS.custom.md` before running Python and use only its recorded invocation and project Conda environment. Do not change the reference project's environment, guess another interpreter, or create additional project environments to work around failures. If the local instructions are missing or fail, resolve the setup before proceeding.
- Metronome targets Python 3.12.16, matching its container and the established local project environment.
- Keep the Python runtime used by local development, CI, and production images compatible. Do not choose an additional Python version without an explicit project decision.
- Record public project dependency and package metadata in tracked manifests and lock files. Keep those declarations compatible with the established runtime.
- Containers must use a pinned, supported Python base image aligned with the established runtime. Do not copy a workstation virtual environment into an image.

## Packaging and Dependencies

- Package each service with a `src/` layout, explicit entry points, and tests. Do not use an arbitrary script in the current working directory as a production interface.
- Declare direct dependencies explicitly and pin the resolved dependency set using the project-approved lock mechanism.
- Update dependency manifests and lock files together. Review lock changes and verify installation in CI.
- Keep development-only dependencies out of production images.
- Add dependencies only for demonstrated requirements; avoid speculative competing frameworks.

Metronome's runtime dependencies are pinned in `services/metronome/requirements.lock`; test dependencies are pinned in `services/metronome/requirements-test.lock`. In the configured project environment, use the recorded Python invocation with `-m pip install -r services/metronome/requirements-test.lock`, then `-m pip install --no-deps --no-build-isolation -e services/metronome`. Run tests with that same invocation followed by `-m pytest services/metronome/tests -q`. Integration and real-clock smoke tests require an isolated stack and explicitly enabled environment variables; see [Local workflows](LOCAL_WORKFLOWS.md).

## Python Code Rules

- Add type annotations to public interfaces and important data structures. Do not suppress type-checker errors broadly.
- Use asynchronous code where concurrent I/O benefits from it. Do not mix synchronous and asynchronous contracts without an explicit boundary, and do not block the event loop.
- Create HTTP, Kafka, and database clients within the application lifecycle, configure timeouts, and close them during graceful shutdown.
- Validate settings at startup. Read secrets from the runtime secret mechanism; never hard-code them or put them in a public example file.
- Keep business logic deterministic and independent of hidden network or filesystem operations. Put external I/O in adapters and repositories.
- Do not add a shared helper package until there is a stable, repeated contract to share.

## Containers

Build runtime images from a pinned OCI base image and the project's dependency lock. Include only the application and its runtime dependencies. Run as a non-root user; exclude a developer environment, development tools, credentials, and local files.

Define the Dockerfile pattern (including multi-stage build and entry point) with the first service and validate it on target Kubernetes node architectures. The process must handle SIGTERM and exit within the configured `terminationGracePeriodSeconds`.

## CI Validation

CI must verify:

- dependency manifests and lock files are consistent;
- formatting, lint, and strict type checking;
- unit tests and required integration/contract tests;
- OCI image build and security checks;
- database migrations and contract compatibility when affected.
