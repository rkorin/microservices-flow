# First Day: Before Cloning

Complete this checklist before downloading the repository. It covers access and workstation readiness only; project-specific setup starts after cloning.

## 1. Request the Required Access

Obtain access through the company's normal onboarding process:

- Corporate identity, SSO, MFA, and VPN (if required).
- Read access to the project repository and its issue tracker.
- Access to the development container registry and package registry, if the project uses private packages or images.
- Access to the approved development secrets manager for local development credentials.
- If you will use the Kubernetes setup: a local Kubernetes context. Request development-cluster access separately if your role requires it.

Production credentials and production Kubernetes access are not required for local onboarding. Never copy production secrets or kubeconfig files to a developer workstation.

## 2. Verify the Workstation

This guide assumes Docker, Git, and Visual Studio Code are already installed. Docker Compose is required for either local workflow. `kubectl`, a running local Kubernetes cluster, and Helm are required only if you choose the Kubernetes setup.

```powershell
git --version
docker version
docker compose version
code --version
```

Confirm Docker is running:

```powershell
docker info
```

For the Kubernetes setup, also confirm `kubectl` and Helm are available and the intended local context is healthy:

```powershell
kubectl version --client
kubectl config get-contexts
helm version --short
kubectl config current-context
kubectl get nodes
kubectl get storageclass
```

The local cluster must have at least one Ready node and a usable default StorageClass for the PostgreSQL persistent volume, or the team must provide the intended `persistence.storageClassName` override. If `kubectl` or Helm is missing, install it only through the approved company software channel. These tools are not needed for the Compose setup.

Check that the default PostgreSQL host port (`5432`) is available, or be prepared to choose another `POSTGRES_HOST_PORT` for Compose or a different local port for `kubectl port-forward`.

## 3. Prepare Git Authentication

Use the company's approved Git credential manager or SSH setup. Do not put access tokens or passwords in a repository URL, shell history, or a tracked file.

Set the author identity used for commits if it is not already configured:

```powershell
git config --global user.name "Your Name"
git config --global user.email "your.work.email@example.com"
```

Obtain the repository URL from the team and verify read access without cloning:

```powershell
git ls-remote <company-repository-url> HEAD
```

If authentication fails, resolve the SSO, VPN, certificate, or repository-permission issue with the appropriate team before proceeding.

## 4. Prepare the Developer Tooling

- Sign in to Visual Studio Code using the company-approved account.
- Wait until after cloning to review `AGENTS.md` and install the project-recommended extensions. Do not install unapproved extensions with access to source code.
- Confirm corporate proxy and certificate settings allow Git, Docker registry, and package registry access.
- Do not install a guessed Python version or global project dependencies before cloning. The current PostgreSQL setup does not require host Python. If your assigned work requires a Python service and its runtime setup is not documented or provided by the company, ask the team before installing or creating an environment.

## Ready to Clone

You are ready to clone when you can authenticate to the repository and Docker is running. For the Kubernetes setup, also verify the local cluster, `kubectl`, Helm, and storage. After cloning, follow the [Docker Compose setup](01-new-developer-setup.md) or the [local Kubernetes setup](02-new-developer-setup-kubernetes.md).
