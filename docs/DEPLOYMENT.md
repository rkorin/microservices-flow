# Build and Deployment

## Target Git-to-Cluster Flow

The intended production workflow is GitOps:

1. A developer pushes a validated change:

   ```powershell
   git push origin main
   ```

2. CI runs tests, type/lint checks, contract validation, and OCI image build.
3. The successful pipeline publishes an immutable image identified by commit SHA (or another unique identifier), validates the artifact, and updates the environment declaration to reference the image digest.
4. Argo CD observes the Git change and reconciles the Kubernetes cluster.
5. Readiness, metrics, and rollout status show whether deployment succeeded. A failed rollout follows a documented rollback or forward-fix process rather than an undocumented manual cluster edit.

After CI, the registry, Argo CD, and access controls are configured, `git push origin main` is the normal application delivery command. A single command cannot safely create a Kubernetes cluster, configure networking, storage, DNS, certificates, and production secrets from scratch. Infrastructure bootstrap is a separate, initially manual, documented operation.

## Release Management

- Git is the source of desired Kubernetes state. Keep environment declarations in a dedicated directory or repository when separate permissions and review are needed.
- Build an image once and promote the same immutable digest between environments. Do not rebuild a nominally identical image for production.
- Automatic deployment to development is acceptable after checks pass. Production promotion may require explicit approval.
- Argo CD is the selected GitOps controller.
- Helm is the selected format for Kubernetes charts and environment-specific values. Avoid building a complex templating framework before it is needed.
- Keep environment configuration in Git without plaintext secrets. Source secrets from an approved secret manager through an external-secrets integration or equivalent.
- Run database migrations in a controlled, observable process compatible with rolling upgrades. Do not let every replica independently run migrations at startup unless the mechanism guarantees single execution.

## Cluster Bootstrap

Before the first production deployment, prepare and verify:

- a multi-node Kubernetes cluster and supported networking between nodes;
- DNS, ingress/load balancing, and TLS termination;
- network policies and baseline RBAC;
- persistent storage and backup restoration;
- a container registry and image-pull credentials;
- Argo CD and restricted Git access;
- secret-manager integration;
- logs, metrics, alerts, and trace access;
- a database migration location and procedure;
- confirmed resource limits, placement policies, and capacity for Kafka/PostgreSQL/Redis.

Initial bootstrap must not require an already-running GitOps controller to install itself. Infrastructure bootstrap and application delivery are separate stages.

## Build and Delivery Security

- CI must not receive production access unless required. Separate image-publishing permissions from GitOps-manifest update permissions.
- Reference production images by digest, not a mutable `latest` tag.
- Use locked dependencies, pinned base images, and least-privilege build permissions.
- Never place tokens in artifacts, Docker layers, build logs, or source code.
- Scan images and dependencies. Document critical exceptions and assign a review date.
- Kubernetes workloads must define non-root execution, resource requests/limits, probes, service accounts, graceful shutdown, and minimum permissions.

## Local Development

Python invocation is workstation-specific: read the ignored `AGENTS.custom.md` and use only the recorded project environment. Compose and the Kafka/Redis Helm charts run a lightweight local dependency stack: one KRaft Kafka broker/controller and a non-persistent Redis cache. They are not production deployments or multi-node Kafka/PostgreSQL availability tests. Metronome has a separate single-replica Helm chart; provision its database secret and create the database schema and Kafka topics before deploying it. A target-cluster rollout remains to be validated.

Do not introduce a `make deploy` or `task deploy` wrapper until it provides one safe, unambiguous operation without hiding risky cluster-wide changes.
