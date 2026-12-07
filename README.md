# Platform Workflows

Reusable GitHub Actions workflows for portable, secure, and maintainable CI/CD.

## Available Workflows

| Workflow             | Purpose                                                                                                  |
| -------------------- | -------------------------------------------------------------------------------------------------------- |
| ci-go.yml            | Go dependency verification, formatting, static analysis, testing, and build                              |
| ci-node.yml          | npm installation, linting, testing, build, and dependency auditing                                       |
| container-build.yaml | Container build, vulnerability scanning, SBOM generation, runtime smoke testing, and registry publishing |

## Design Principles

- Portable application contracts
- Least privilege
- Immutable workflow references
- Reproducible dependency installation
- No production credentials in CI
- Compatibility with container-based deployment targets
- Incremental adoption without unnecessary abstraction

## Usage

Call reusable workflows from application repositories using `workflow_call` inputs and pin the workflow reference to a reviewed commit SHA.

## Status

Pilot-validated using lrc-translate (Go and React).

Reusable CI, container builds, security scanning, SBOM generation,
runtime smoke testing, and registry publishing are supported.

Production deployment integration is planned for a later phase.


## Shared CI/CD Platform

Stable Phase 16 baseline: v0.7.1

Immutable workflow reference:

`1d88daa6ce6cbb6eb47cf39a1f6416437ce6a2a4`

### Platform Responsibilities

The platform provides reusable workflows for language validation,
source security, risk-based pull request classification, container
validation, release metadata, deployment, rollback, and deployment
record synchronization.

Application repositories remain responsible for application code,
tests, dependency definitions, container build contracts, health
endpoints, and application-specific configuration.

### Delivery Policies

| Policy    | Staging   | Production          |
| --------- | --------- | ------------------- |
| ci-only   | Disabled  | Disabled            |
| manual    | Automatic | Manual promotion    |
| automatic | Automatic | Automatic promotion |

All deployment policies require successful main-branch validation
before an official release can be published.

### Pull Request Validation

Pull requests always run the required language and source security
checks.

Container validation may be skipped only for eligible modifications
that match a reviewed application-specific allowlist.

Added, deleted, renamed, and unclassified files require full
container validation.

Configure an always-running aggregate validation job as a required
status check. Do not directly require conditionally absent internal
container jobs.

Production release verification must still require the complete
main-branch validation job set.

### Release Lifecycle

Application PR
→ Required validation
→ Protected main branch
→ Full CI
→ Immutable OCI image
→ Signed provenance
→ Release metadata
→ Verified staging deployment
→ Production compatibility gates
→ Production promotion
→ Protected deployment record PRs

Staging and production promote the same immutable image digest.

### Operational Recovery

Manual promotion, rollback, and record synchronization are supported
through reusable workflows.

A deployment record failure does not automatically mean that the
application deployment failed. Verify runtime state before choosing
a recovery action.

Use record synchronization to reconcile verified deployment evidence
without rebuilding or redeploying the application.

### Reference Implementations

- Portfolio API: Java, Spring Boot, PostgreSQL, Redis.
- LRC Translate: Go, React, SQLite.
- Serverless Lab: Go, CI-only reference.

### Runtime Compatibility

Application images have been validated with Docker and rootless
Podman.

The current shared production deployment executor uses Docker Compose.
Podman compatibility of the complete deployment executor is not
claimed.

Infrastructure provisioning and restricted deployment authorization
are maintained in platform-infra.

### Safety Boundaries

Incompatible database migrations require controlled operator
maintenance.

Application rollback restores a previous verified application image
when schema compatibility permits it.

Database backups are never restored automatically.

Protected deployment records use bounded merge retries without
bypassing required status checks or branch protection.

