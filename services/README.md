# Vendored services

`auth`, `catalog`, `orders`, `payments` and `web` are copied unchanged from
[hemanth361/qualitygate](https://github.com/hemanth361/qualitygate) (`services/`, commit `f4fc1fb`, 2026-12-08).
QualityGate is a SHA-256 git repository, which `actions/checkout` and git submodules in most tooling
do not handle, so the five `app.py` files are vendored instead of fetched.

Only the `Dockerfile` differs: one image holds all five apps and runs as a non-root user (UID 10001),
so the Helm chart can enforce `runAsNonRoot` and a read-only root filesystem.
