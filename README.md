# k8s-ephemeral-envs

[![ephemeral-env](https://github.com/hemanth361/k8s-ephemeral-envs/actions/workflows/ephemeral-env.yml/badge.svg)](https://github.com/hemanth361/k8s-ephemeral-envs/actions/workflows/ephemeral-env.yml)

A throwaway Kubernetes environment for every pull request. GitHub Actions starts a
[kind](https://kind.sigs.k8s.io/) cluster, installs the five
[QualityGate](https://github.com/hemanth361/qualitygate) microservices with Helm into a `pr-<n>` namespace,
runs the smoke and API suites **inside the cluster** with `helm test`, then tears everything down and
checks that the teardown actually happened.

## Why

Shared staging environments get stale, collide between branches and hide which commit broke what.
A per-PR environment gives each change its own clean stack, and the result is tied to that commit.
The pipeline is built to fail loudly: readiness gates, a policy check on the rendered manifests,
an exact-count test gate, and a teardown that errors if anything survives.

## Architecture

```mermaid
flowchart LR
    PR["pull_request / push"] --> U["unit job<br/>ruff + 41 pytest<br/>(py3.10, 3.12)"]
    PR --> C["chart job<br/>helm lint --strict<br/>helm template → policy check"]
    U --> E
    C --> E
    subgraph E["ephemeral-env job (ubuntu-24.04 runner)"]
        direction TB
        K["kind create cluster"] --> B["docker build<br/>shop-services:&lt;sha&gt;, shop-tests:&lt;sha&gt;"]
        B --> L["kind load docker-image<br/>(no registry)"]
        L --> N["namespace pr-&lt;n&gt;<br/>labels: ephemeral, pr<br/>annotations: sha, expires-at"]
        N --> H["helm upgrade --install --wait"]
        H --> T["helm test → pytest Pod in pr-&lt;n&gt;"]
        T --> R["TTL reaper check"]
        R --> D["teardown: uninstall, delete ns,<br/>kind delete; verify gone"]
    end
    subgraph NS["namespace pr-&lt;n&gt;"]
        direction LR
        web --> orders
        web --> auth
        web --> catalog
        orders --> auth
        orders --> catalog
        orders --> payments
        tests["incluster-tests Pod"] -.->|cluster DNS| web & orders & auth & catalog & payments
    end
    H -.-> NS
```

## What runs where

| Piece | Path | What it does |
|---|---|---|
| Services | `services/` | QualityGate's auth, catalog, orders, payments, web, vendored unchanged ([why](services/README.md)); one non-root image |
| Helm chart | `charts/shop/` | One Deployment + Service per service from `values.yaml`; readiness/liveness on `/health`; requests/limits; `runAsNonRoot`, read-only root FS, all capabilities dropped, no service-account token |
| In-cluster suite | `incluster/` | 25 pytest checks baked into `shop-tests:<sha>` and run by `helm test` inside the PR namespace |
| Env tooling | `envtools/` | `name` (DNS-1123-safe, collision-proof namespace names), `namespace` (PR/SHA/TTL metadata), `reap` (TTL reaper), `policy` (manifest guardrails), `timing`/`summary` (phase timings, test-count gate) |
| Unit tests | `tests/` | 41 tests, including one that starts all five services locally and runs the in-cluster suite against them |
| Workflow | `.github/workflows/ephemeral-env.yml` | unit → chart → ephemeral-env |

### The in-cluster suite (25 must pass)

- **Smoke (7):** `/health` on all 5 services under 1 s each, seeded catalog, storefront login form.
- **API (9 + 1 xfail):** login/validate, order happy path decrements stock, owner-only order reads,
  401 without a token, 402 on the decline card, 409 out of stock, 404 unknown product, 422 on zero quantity.
- **Storefront (3):** form login sets a cookie session, buy flow renders a confirmation, `/products` needs a session.
- **Cluster (6):** the Pod runs in the expected PR namespace; each service answers on its
  `<svc>.<ns>.svc.cluster.local` FQDN. These skip outside Kubernetes.

**Known defect, pinned:** `orders` reserves stock before charging and never releases it when payment
fails with 402. `test_declined_payment_releases_reserved_stock` is `xfail(strict=True)`: it documents the
bug today and turns red the day a compensating release lands, so the marker gets removed.

### Guardrails

- **Policy check** on the real `helm template` output: pinned non-`latest` image tags, no
  `imagePullPolicy: Always` (it breaks side-loaded images), probes, CPU/memory requests and limits,
  non-root, no privilege escalation, read-only root FS, no auto-mounted token, `ephemeral/pr` label.
  A negative step renders with `image.tag=latest` and fails the job if policy accepts it.
- **Exact gate:** the summary step fails unless the `helm test` log shows at least 25 passed.
- **Verified teardown:** after `helm uninstall` and `kubectl delete namespace --wait`, the job fails if
  the namespace or the kind cluster still exists. Runs under `if: always()`.
- **TTL reaper:** on a per-run kind cluster nothing outlives the runner. On a shared cluster, a cancelled
  run would leave a namespace behind, so every namespace carries `ephemeral/expires-at` and
  `python -m envtools reap` deletes only `ephemeral=true` namespaces past their TTL (never `kube-*` or
  `default`, never ones without a parseable TTL). CI exercises it against the real cluster.
- **Concurrency:** a new push to the same PR cancels the previous run.
- **Script injection:** branch names reach shell steps through `env`, not inline `${{ }}`.

## Results

Measured on a GitHub-hosted `ubuntu-24.04` runner, first run on `main`
([run 48816027649](https://github.com/hemanth361/k8s-ephemeral-envs/actions/runs/48816027649), namespace `br-main`).
Numbers come from the job's `timings.jsonl` artifact, not estimates.

| Phase | Seconds |
|---|---:|
| kind cluster up (`--wait 120s`) | 38.3 |
| build both images (cold, no layer cache) | 12.3 |
| side-load images into kind | 3.3 |
| `helm upgrade --install --wait` (5 Deployments ready) | 6.6 |
| `helm test` (Pod start + 26 checks in-cluster) | 4.3 |
| verified teardown (uninstall, delete ns, delete cluster) | 6.5 |
| **total, PR open → clean slate** | **71.3** |

| Check | Result |
|---|---|
| In-cluster suite | 25 passed, 1 xfailed (the pinned stock-leak defect), pytest time 0.33 s |
| TTL reaper on the live cluster | expired `stale-demo` deleted, live namespace kept |
| Teardown verification | namespace gone, cluster gone |
| Unit tests | 41 passed on Python 3.10 and 3.12 |
| Chart | `helm lint --strict` clean; 0 policy violations; `latest` tag rejected |

Cluster creation is over half the wall time. Next lever: a pre-baked kind node image or a shared
cluster with one namespace per PR (the TTL reaper is already built for that).

## Run it yourself

Unit tests (no Docker needed; the integration test starts the services as local processes):

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest -q
```

Full environment (needs Docker, kind, kubectl, Helm 3):

```bash
TAG=dev NS=$(python -m envtools name --ref "$(git branch --show-current)")
kind create cluster --name ephemeral
docker build -t shop-services:$TAG services && docker build -t shop-tests:$TAG incluster
kind load docker-image shop-services:$TAG shop-tests:$TAG --name ephemeral
python -m envtools namespace "$NS" --sha "$(git rev-parse HEAD)" | kubectl apply -f -
helm upgrade --install shop charts/shop -n "$NS" --set image.tag=$TAG --set tests.expectedNamespace="$NS" --wait
helm test shop -n "$NS" --logs
kind delete cluster --name ephemeral
```

## Limits

- kind on a GitHub-hosted runner is a single node: this tests deployment wiring, probes, DNS and the
  API behaviour, not multi-node scheduling, autoscaling or real ingress.
- Services keep state in memory, so there is no database migration step to exercise yet.
- Not run locally on the author's machine (no Docker there); GitHub Actions is where the cluster runs.

## License

MIT
