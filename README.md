# Platform Workflows

Reusable GitHub Actions workflows that provide a shared CI/CD pipeline for
application repositories: language validation, source security scanning,
container build and release, signed provenance, deployment, rollback, and
deployment record synchronization.

Application repositories call these workflows through `workflow_call` and stay
responsible for their own code, tests, dependency definitions, Dockerfile,
health endpoints, and runtime configuration.

## Implementing CI/CD From This Repository

Start here when asked to "implement CI/CD from platform-workflows", whether you
were given this repository's URL or a local clone. The request names the
application to work on; if it does not, use the current project. Do not change
this repository.

**Ask before implementing.** Every application differs, so do not go straight
from the request to editing files.

1. **Inspect, read-only.** Compare a local clone of this repository with
   `origin/main` first, because it may be outdated. In the application, check
   the stack and versions, lockfiles, tests, Dockerfile, health endpoint,
   database, existing workflows, and any current deployment.
2. **Choose a path** and read only the documents for it:

   | Situation | Read |
   | --- | --- |
   | Docker Compose server with the shared runtime installed | [Server onboarding](docs/onboarding/server.md) |
   | New server, or one without the shared runtime | [Server setup](docs/server-setup.md), then server onboarding |
   | PaaS such as Vercel | [PaaS onboarding](docs/onboarding/paas.md) |
   | CI without deployment | [CI-only onboarding](docs/onboarding/ci-only.md) |
   | Stack other than Go + React + SQLite, or a package manager other than npm | Also [stack notes](docs/onboarding/stack.md) |

3. **Report and ask.** Summarize what you found, what differs from the
   templates, and what is unsupported. Then ask about everything the
   repository does not answer:
   - deployment path, target host, domain, and ports;
   - delivery policy (`ci-only`, `manual`, or `automatic`) and deployment records;
   - registry and image name;
   - existing CI, deployment triggers, or production data that must be kept;
   - missing prerequisites, such as tests, a health endpoint, or a Dockerfile:
     add them, or stop there?

   Offer a recommended answer for each question. Do not ask what the code
   already shows, and never ask for secret values in chat.
4. **Propose a plan** listing the files to change and the manual steps left to
   the owner. Wait for explicit approval.
5. **Implement in stages** on a new branch, starting with `policy: ci-only`,
   `records: false`, and `force-full: true`. Copy callers from
   [`examples/phase16/`](examples/phase16/) and replace `__PLATFORM_SHA__`
   with the commit SHA of the [latest stable release](#versioning).
6. **Ask again** before each push, pull request, merge, GitHub settings or
   secret change, server change, and production deployment, unless the approved
   plan already covers it. If something differs from the documents along the
   way, stop and ask instead of guessing.

The server path keeps staging and production of one application on the same
host. It supports Go, Node.js, Java (Maven), and PHP (Composer), with SQLite, PostgreSQL (Flyway
or goose), or no database. Anything else needs platform work first; propose
`ci-only` or ask. That path also needs access to the private `platform-infra`
repository. The documents are written in Indonesian. If they disagree with the
workflows or examples in this repository, the workflows and examples win.

## Architecture

```text
Application repository (.github/workflows/ci.yaml)
  ├─ pr-plan.yaml            classify changes (container validation, non-app changes)
  ├─ ci-go / ci-node / ci-java / ci-php
  ├─ source-security.yaml    Trivy secret and dependency scan
  ├─ container-release.yaml  build, scan, SBOM, smoke test, publish, attest, metadata
  ├─ ci-gate.yaml            single required status check
  └─ delivery.yaml           policy-driven delivery (push to main only)
        ├─ deploy.yaml               stage → staging, promote → production
        └─ deployment-record.yaml    protected PR to platform-infra
```

Deployments are executed over SSH by a restricted runtime on the target host,
which is provisioned by [platform-infra](https://github.com/Rizz404/platform-infra).
The workflows never execute caller source code during release verification or
deployment; trusted scripts are checked out from this repository at the
workflow's own commit (`job.workflow_sha`).

## Reusable Workflows

| Workflow | Purpose |
| --- | --- |
| [`ci-go.yaml`](.github/workflows/ci-go.yaml) | `go mod download`/`verify`, `gofmt` check, `go vet`, `go test -cover`, `go build`, `govulncheck`, and a whole-working-tree drift check |
| [`ci-node.yaml`](.github/workflows/ci-node.yaml) | Frozen install, optional `lint` and `test` scripts, `build`, high-severity audit, and a whole-working-tree drift check, for npm, Bun, pnpm, or Yarn 4 (see [Node.js package managers](#nodejs-package-managers)) |
| [`ci-java.yaml`](.github/workflows/ci-java.yaml) | `./mvnw -B -ntp verify` with the Maven Wrapper and a whole-working-tree drift check |
| [`ci-php.yaml`](.github/workflows/ci-php.yaml) | `composer validate --strict`, install from `composer.lock`, optional Vite build (`node-version`), the `lint` and `test` Composer scripts, `composer audit`, and a whole-working-tree drift check |
| [`source-security.yaml`](.github/workflows/source-security.yaml) | Trivy filesystem scan for secrets and HIGH/CRITICAL dependency vulnerabilities |
| [`pr-plan.yaml`](.github/workflows/pr-plan.yaml) | Decides whether a pull request requires container validation, and whether a change affects the application |
| [`container-build.yaml`](.github/workflows/container-build.yaml) | Buildx image build, Trivy secret/vulnerability scan, CycloneDX SBOM, runtime smoke test, and optional Docker Hub publishing |
| [`image-scan.yaml`](.github/workflows/image-scan.yaml) | Trivy secret and vulnerability scan of a published image, for the checks a [flash release](#flash-release) skipped |
| [`container-release.yaml`](.github/workflows/container-release.yaml) | `container-build.yaml` plus signed build provenance (`actions/attest`) and release metadata generation |
| [`ci-gate.yaml`](.github/workflows/ci-gate.yaml) | Fail-closed aggregate check over language, security, plan, and container results |
| [`delivery.yaml`](.github/workflows/delivery.yaml) | Applies the delivery policy: staging, production, and deployment records |
| [`deploy.yaml`](.github/workflows/deploy.yaml) | Verifies a release on the runner and sends a `stage`, `promote`, `direct`, `rollback`, or `status` request to the target host |
| [`rollback.yaml`](.github/workflows/rollback.yaml) | Manual production rollback to the previous verified release |
| [`deployment-record.yaml`](.github/workflows/deployment-record.yaml) | Opens and merges a protected pull request in the infrastructure repository with verified deployment evidence |

`source-security.yaml` accepts an optional `runner` input (default `ubuntu-24.04`)
that sets `runs-on`. Point it at a self-hosted runner only from a private
repository. The runner needs Linux with bash, git, curl, tar and python3; Docker
and sudo are not needed. Preinstall the Trivy version named in the workflow to
skip its download. The other reusable workflows always run on GitHub-hosted
runners.

All third-party actions are pinned to full commit SHAs. Dependabot keeps them
updated weekly.

### Node.js package managers

`ci-node.yaml` selects the toolchain with two inputs. `package-manager-version`
must be an exact version (no ranges or `latest`) and is required unless
`package-manager` is `npm`.

| `package-manager` | Lockfile | Install | Audit |
| --- | --- | --- | --- |
| `npm` (default) | `package-lock.json` | `npm ci` | `npm audit --audit-level=high` |
| `bun` | `bun.lock` (`bun.lockb` is rejected) | `bun install --frozen-lockfile` | `bun audit --audit-level=high` |
| `pnpm` | `pnpm-lock.yaml` | `pnpm install --frozen-lockfile` | `pnpm audit --audit-level high` |
| `yarn` (4 or newer) | `yarn.lock` | `yarn install --immutable` | `yarn npm audit --all --recursive --severity high` |

Node.js is always installed, because lint, test, and build scripts run on it.
The remaining steps call `<package-manager> run lint`, `run test`, and
`run build`, so the application must define those scripts.

### Adding a language or package manager

Each language has one `ci-<language>.yaml`; package managers are an input of
that file, never a separate workflow. Every `ci-*` workflow must:

1. Fail on an unsupported package manager, a missing lockfile, or a lockfile
   format that Trivy and Dependabot cannot read.
2. Install with a frozen lockfile.
3. Run lint or format checks, tests, and the build.
4. Run the ecosystem's native dependency audit. The exception is Java, whose
   audit is covered by `source-security.yaml`.
5. End with `git diff --exit-code` over the whole working tree.
6. Pin every action to a full commit SHA and keep the job name stable.
7. Come with a fixture in `tests/fixtures/` and a job in
   `regression-languages.yaml`. Lockfile formats must also be asserted in the
   `Lockfile Scan Regression` job, because Trivy exits 0 when it cannot parse a
   lockfile.
8. Add its manifest and lockfile names to `DEPENDENCY_FILES` in
   `scripts/ci/plan.py` and a case in `scripts/ci/test_plan.py`.

Planned ecosystems, one per release when a repository needs them: Python
(uv, pip, poetry), Flutter/Dart, Java with Gradle, and .NET.

### Third-party outages

Calls to services outside this repository are retried (three attempts, about
five minutes at most) by [`scripts/ci/transient.py`](scripts/ci/transient.py).
An attempt counts as an outage only when its output matches a network error
(timeout, connection refused or reset, DNS failure, HTTP 429 or 5xx) or when it
hangs past its time limit. Anything else, including real findings, keeps the
tool's own exit code and is never retried.

| Step | When the service stays unreachable |
| --- | --- |
| `npm`/`bun`/`pnpm`/`yarn audit`, `composer audit`, `govulncheck` | Skipped with a `::warning::` and a line in the job summary |
| Trivy dependency and image vulnerability scan | Uses the cached database; skipped with a warning only when no database exists at all |
| Trivy secret scan | Needs no database, so it never depends on the outage |
| Dependency install (including `composer install`), `go mod download`, `docker push` | Fails after the retries |
| SSH to the deployment host | Retried only while the TCP connection is never established (the host received nothing); a dropped connection, an authentication error or a host-side failure is never retried |
| Artifact attestation (Sigstore) | Fails after the retries, because `verify.py` requires it before any deploy |

A skipped check never hides a finding: if the audit or scan runs and reports a
vulnerability, the job fails. Look for `skipped` warnings in the run summary,
since a green run with one means that check did not happen.

### Container validation

`container-build.yaml` tags the image as `<image-name>:<commit-sha>` and fails on
HIGH or CRITICAL vulnerabilities. The smoke test runs the image and polls
`health-path` on `container-port`, either standalone (with optional
`smoke-env`) or together with disposable dependencies declared in a trusted
Compose file (`smoke-compose-file`). Images are published only when `publish`
is `true`. Trivy reports and the SBOM are uploaded as workflow artifacts.

A Go application can compile on the runner instead of inside the image build,
which reuses compiled dependencies between runs. Pass `go-version` and
`go-binaries`, for example `'{"main":"./app/main.go"}'`, and copy the binaries
in the Dockerfile from a stage named `binaries`. The compiled files replace that
stage in CI, while a local `docker build` still compiles them in the image. The
packages are resolved in `context`, which must contain `go.mod`.

### Pull request classification

[`scripts/ci/plan.py`](scripts/ci/plan.py) is conservative. Container
validation may be skipped only when every change is a modification (`M`) of a
path that matches the caller's `fast-paths` regular expressions. Added,
deleted, renamed, or mode-changed files, paths related to migrations, schema,
configuration, security, authentication, Docker, Compose, or dependency
manifests, and any classification error always require full validation.
`force-full: true` disables the fast path.

Configure the always-running gate job (the job that calls `ci-gate.yaml`) as the
required status check. Do not require the conditionally skipped container job
directly.

### Non-app changes

`non-app-paths` is a JSON array of regular expressions (full match on the
repository path) for files that no build, test, lint, or deploy step reads.
When every change matches, `pr-plan.yaml` sets the `app-changed` output to
`false`: tests, the dependency scan, the container, and delivery are skipped,
while the plan, the secret scan, and the gate still run.

- Anything else gives `app-changed=true`: the default `[]`, `force-full: true`,
  a path outside the list, symlinks, submodules, mode changes, workflows,
  Dockerfiles, `.dockerignore`, `.gitignore`, `.gitattributes`, Compose files,
  dependency manifests, invalid JSON, or any classification error.
- On a pull request the merge commit is compared with its base.
- On a push to `main`, every first-parent commit since the newest successful
  `baseline-job` (default `Delivery / production / Deploy or recover`) is
  checked, so a failed release is never skipped. A repository without delivery
  sets `baseline-job` to a job that proves the commit was validated.
- "Re-run all jobs" on `main` always runs everything. Use it to redeploy the
  current head after a skipped run.
- A rolled back production stays rolled back: a later non-app merge does not
  deploy.

The caller's plan job needs `contents: read` and `actions: read`, and must run
on both pull requests and pushes. Skip inside the reusable workflows with
`skip` (`ci-*.yaml`) and `secrets-only` (`source-security.yaml`), never with
`if` on the calling job: the required check name would disappear. Pass
`app-changed` to `ci-gate.yaml`. Do not use `paths` or `paths-ignore` triggers,
because required checks would stay pending.

To turn skipping off for one repository, set `force-full: true`.

### Release metadata and verification

On pushes to `main`, `container-release.yaml` produces a JSON metadata
document (schema version 1) containing the repository, source SHA, image
digest reference, workflow run identity, and attestation ID
([`scripts/release/release.py`](scripts/release/release.py)).

Before any deployment, [`scripts/release/verify.py`](scripts/release/verify.py)
confirms that:

- the release run belongs to the caller's `.github/workflows/ci.yaml` on
  `main` and matches the registered workflow ID;
- every job listed in `CD_REQUIRED_JOBS` succeeded (the list must include the
  `Release metadata` job);
- the image repository and signed provenance match the release.

`deploy.yaml` additionally checks that the release source SHA is still the
current head of `main`.

## Delivery Policies

`delivery.yaml` accepts one of three policies:

| Policy | Staging | Production |
| --- | --- | --- |
| `ci-only` | Disabled | Disabled |
| `manual` | Automatic on push to `main` | Manual promotion |
| `automatic` | Automatic on push to `main` | Automatic after successful staging |

When `records: true`, verified staging and production evidence is written to
the infrastructure repository through `deployment-record.yaml`.

Staging and production always use the same immutable image digest. Production
promotion uses the release that is currently active in staging.

### Flash release

A flash release trades safety checks for time. It skips the image scan, the
smoke test, and staging, and releases straight to production. Tests, the source
scan, the repository secret scan, provenance, the backup, and the health check
on the host still run, and the host restores the previous image when the new one
is unhealthy. Production can be down until that finishes.

It is off by default. To enable it for a repository with `policy: automatic`:

1. Set `direct_enabled: true` in the production configuration on the host
   (platform-infra).
2. Pass `flash-label: flash` to `pr-plan.yaml` and grant its job
   `pull-requests: read`.
3. Pass `flash: ${{ needs.plan.outputs.flash == 'true' }}` to
   `container-release.yaml` and `delivery.yaml`.
4. Add a job that calls `image-scan.yaml` with the published digest when
   `flash` is `true`. The image must be publicly readable.

A merge to `main` is a flash release only when its pull request carries the
label. The normal path is used instead when the change touches a migration,
schema, or SQL file, when an earlier application change has not reached
production, when the run is a re-run, with `force-full: true`, or when anything
cannot be determined. Staging keeps its previous release until the next normal
release.

## Consumer Configuration

### Repository variables and secrets

| Name | Type | Used by |
| --- | --- | --- |
| `DOCKERHUB_USERNAME` | Variable | Container publishing |
| `DOCKERHUB_TOKEN` | Secret | Container publishing (pass only on pushes to `main`) |
| `CD_APPLICATION` | Variable | Application slug registered on the target host |
| `CD_IMAGE_REPOSITORY` | Variable | Expected image repository |
| `CD_REQUIRED_JOBS` | Variable | JSON array of job names that must succeed in the release run |
| `CD_RELEASE_WORKFLOW_ID` | Variable | Numeric ID of the caller's CI workflow |
| `CD_HOST`, `CD_PORT` | Variables | Deployment host and SSH port |

### GitHub environments

| Environment | Secrets | Variables |
| --- | --- | --- |
| `staging`, `production` | `CD_SSH_KEY` (unencrypted private key), `CD_KNOWN_HOSTS` | Environment-specific overrides of the variables above, if needed; optional `CD_TS_CLIENT_ID`, `CD_TS_AUDIENCE`, `CD_TS_HOST` |
| `deployment-records` | `CD_APP_PRIVATE_KEY` | `CD_APP_CLIENT_ID`, `CD_INFRA_OWNER`, `CD_INFRA_REPOSITORY`, `CD_BOT_LOGIN` |

`deploy.yaml` validates the SSH key format and that `CD_KNOWN_HOSTS` contains
the deployment host before connecting. Host key checking is always strict.

When `CD_TS_CLIENT_ID` is set, the runner joins the tailnet as `tag:ci` through
Tailscale workload identity federation (OIDC, no stored secret) and connects to
`CD_TS_HOST`. The host key is still verified against the `CD_HOST` entry in
`CD_KNOWN_HOSTS`. If joining the tailnet fails or `CD_TS_HOST` is unreachable,
the job falls back to `CD_HOST` with a warning. The path is chosen before the
request is sent and the request is never retried, so a deployment cannot run
twice. Unset `CD_TS_CLIENT_ID` to always use the public address.

### Caller requirements

- The CI workflow file must be `.github/workflows/ci.yaml`.
- Jobs that publish, attest, or deploy need `attestations: write`,
  `id-token: write`, or `actions: read`/`attestations: read` as shown in the
  examples.
- Use one concurrency group (for example `platform-cd`) for CI, deployment,
  rollback, and record workflows so lifecycle operations are serialized.
- Pin every reusable workflow call to the same reviewed commit SHA of this
  repository.

## Usage

Copy a template from [`examples/phase16/`](examples/phase16/) into the
application repository:

| Example | Purpose |
| --- | --- |
| `go-node-ci.yaml` | Go backend and Node.js frontend CI with delivery |
| `java-ci.yaml` | Java (Maven) CI with delivery |
| `php-ci.yaml` | PHP (Composer) and Node.js CI with delivery |
| `deploy-production.yaml` | Manual production promotion of the staged release |
| `rollback-production.yaml` | Manual production rollback |
| `sync-deployment-record.yaml` | Reconcile a deployment record without redeploying |

Replace `__PLATFORM_SHA__` on every `uses:` line with the commit SHA of the
[latest stable release](#versioning), and add `package-manager` (plus
`package-manager-version` unless it is `npm`) to `ci-node.yaml` calls. Also
replace the example image name, language versions, working directories, port,
and health path before use. The examples README describes the
recommended onboarding order. Start with `policy: ci-only`, `records: false`,
and `force-full: true`, then enable delivery after the target host and
deployment records are registered in platform-infra.

Minimal Go service with CI only:

```yaml
jobs:
  backend:
    uses: Rizz404/platform-workflows/.github/workflows/ci-go.yaml@__PLATFORM_SHA__
    with:
      go-version: "1.27.5"

  container:
    needs: backend
    uses: Rizz404/platform-workflows/.github/workflows/container-build.yaml@__PLATFORM_SHA__
    with:
      image-name: docker.io/<namespace>/<image>
      container-port: 8080
      health-path: /api/health
      publish: ${{ github.event_name == 'push' && github.ref == 'refs/heads/main' }}
      registry-username: ${{ vars.DOCKERHUB_USERNAME }}
    secrets:
      registry-token: ${{ github.event_name == 'push' && github.ref == 'refs/heads/main' && secrets.DOCKERHUB_TOKEN || '' }}
```

### Versioning

Releases are tagged (`vMAJOR.MINOR.PATCH`). Callers reference the commit SHA
of a reviewed tag rather than the tag name or `main`. Always look up the latest
stable release instead of copying a version from documentation or another
repository:

```sh
gh api repos/Rizz404/platform-workflows/tags --jq '[.[] | select(.name | contains("-") | not)][0] | .name + " " + .commit.sha'
```

## Operational Recovery

| Situation | Action |
| --- | --- |
| Production promotion required under `manual` policy | Run the caller's *Deploy production* workflow |
| Production release must be reverted | Run *Rollback production*; it restores the previous verified release when database compatibility allows it |
| Deployment succeeded but the record PR failed | Verify runtime state, then run *Synchronize deployment record* |

Record synchronization reads verified status from the host and does not
rebuild or redeploy. Record PRs are merged with bounded retries and never
bypass branch protection. Database backups are never restored automatically;
incompatible schema changes require operator maintenance on the host.

## Repository Structure

```text
.github/workflows/   Reusable workflows and this repository's own validation
docs/                Onboarding guides per deployment path and server setup
examples/            Copy-ready caller workflows
scripts/ci/          Pull request classifier, third-party retry helper, Trivy database preparation, and tests
scripts/release/     Release metadata, verification, and record scripts with tests
tests/fixtures/      Go, Node.js (npm, Bun, pnpm, Yarn), Java, PHP, and Compose fixtures for regression runs
```

## Testing

Run the Python unit tests locally (Python 3, standard library only):

```sh
python3 -m unittest discover -s scripts/release -p 'test_*.py' -v
python3 -m unittest discover -s scripts/ci -p 'test_*.py' -v
```

Lint workflows with [actionlint](https://github.com/rhysd/actionlint):

```sh
go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.11
actionlint -ignore 'property "workflow_(repository|sha)" is not defined in object type'
```

On every pull request and push to `main`, this repository runs:

| Workflow | Checks |
| --- | --- |
| `validate.yaml` | actionlint and the Python unit tests |
| `regression-languages.yaml` | `ci-node.yaml` (npm, Bun, pnpm, Yarn), `ci-java.yaml`, `ci-php.yaml`, and a Trivy lockfile parsing check against the fixtures |
| `regression-standalone.yaml` | `ci-go.yaml` and a standalone container smoke test |
| `regression-compose.yaml` | Container smoke test with Compose dependencies |
| `regression-transient.yaml` | Audit skipped on a dead registry, install still failing, Trivy skipping without a database, secret scan still failing |
| `regression-skip.yaml` | Skipped language jobs keep their check names, the secret-only scan and gate pass, and old plan callers still start |

## Runtime Compatibility

Application images are standard OCI images and can run on Docker or rootless
Podman. The deployment executor on the target host uses Docker Compose.

## Related Repositories

| Repository | Role |
| --- | --- |
| [platform-infra](https://github.com/Rizz404/platform-infra) | Ansible provisioning, deployment runtime, and deployment records |
| [lrc-translate](https://github.com/Rizz404/lrc-translate) | Go and React consumer with `automatic` delivery |
| [portfolio-api](https://github.com/Rizz404/portfolio-api) | Java and Spring Boot consumer with `automatic` delivery |
| [inventory-api](https://github.com/Rizz404/inventory-api) | Go consumer with PostgreSQL (goose) and `automatic` delivery |
| [inventory-web](https://github.com/Rizz404/inventory-web) | Stateless React consumer with `automatic` delivery |
| [platform-serverless-lab](https://github.com/Rizz404/platform-serverless-lab) | Stateless Go consumer using CI and container build only |
| [centralized-monitoring-deployment](https://github.com/Rizz404/centralized-monitoring-deployment) | Monitoring for the deployed applications |
