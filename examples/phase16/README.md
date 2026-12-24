
# Shared CI/CD — Consumer Examples

## Purpose

These examples provide reusable CI/CD entry points for
applications using the shared delivery platform.

## Available examples

| File                        | Purpose                     |
| --------------------------- | --------------------------- |
| go-node-ci.yaml             | Go and Node.js CI           |
| java-ci.yaml                | Java Maven CI               |
| php-ci.yaml                 | PHP and Node.js CI          |
| deploy-production.yaml      | Manual production promotion |
| rollback-production.yaml    | Production recovery         |
| sync-deployment-record.yaml | Record reconciliation       |

## Application prerequisites

- Reproducible dependency installation and lockfiles.
- Automated tests and language-specific validation.
- Docker/Podman-compatible container image.
- Non-root runtime and stable storage identity.
- Application health and business smoke endpoints.
- Explicit runtime configuration and environment contract.

## Initial onboarding

1. Copy the appropriate CI example to .github/workflows/ci.yaml.
2. Configure actual language versions and working directories.
3. Configure the actual image repository, port and health path.
4. Configure registry credentials.
5. Use the same reviewed platform commit SHA in all callers.
6. Keep force-full enabled and fast-paths and non-app-paths empty initially.
7. Keep delivery policy ci-only and records disabled.
8. Open a pull request and validate all required jobs.
9. Register required checks before enabling optimized PR validation.
10. Merge and verify the published image and provenance.

The example image name is illustrative and must be replaced.

Repositories without artifact attestation entitlement must
retain the supported CI-only container-build workflow.

## Deployment onboarding

1. Provision the application layout through platform-infra.
2. Register trusted Compose and environment configuration.
3. Register application and environment target configuration.
4. Configure scoped deployment SSH credentials.
5. Register repository, image and required job variables.
6. Enable manual delivery policy.
7. Validate automatic staging and backup/recovery behavior.
8. Perform controlled production promotion.
9. Enable automatic production only after acceptance.

Never copy production credentials or storage identifiers
from another application.

## Deployment records

Register a trusted infrastructure manifest containing:

- deployment_image
- deployment_revision
- deployment_sequence

Configure the deployment-records environment with the
approved GitHub App credentials and application variables.

Enable records only after manifest registration and
protected pull request validation are operational.

## Delivery policies

| Policy    | Behavior                             |
| --------- | ------------------------------------ |
| ci-only   | CI, build and release only           |
| manual    | Automatic staging, manual production |
| automatic | Automatic staging and production     |

## Platform upgrades

Use a single immutable reviewed platform commit SHA across
all release and delivery callers.

Existing consumers must preserve their required check names,
security coverage, smoke tests and runtime contracts.

Normal application releases do not require manual SHA,
digest or release metadata updates.

## Runtime compatibility

Local development may use Podman.
Target deployment may use Docker.

Both environments must consume compatible OCI images and
preserve equivalent application runtime contracts.
