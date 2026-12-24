# Onboarding: PaaS

Untuk agent: selesaikan dulu [Implementing CI/CD From This Repository](../../README.md#implementing-cicd-from-this-repository). Jangan mengubah apa pun sebelum pemilik menyetujui rencana.

Ganti `__PLATFORM_SHA__` dengan SHA rilis stabil terbaru, lihat [A1](server.md#a1-prasyarat-dan-identitas-project). Input Node.js dijelaskan di [Package manager Node.js](stack.md#package-manager-nodejs).

Gunakan shared CI yang sama sesuai stack; deployment authority adalah provider native atau custom workflow, bukan kedua-duanya. Template di bawah memakai pola frontend non-container bila target tidak membutuhkan OCI image. Provider-specific deployment belum diuji end-to-end pada baseline. Verifikasi feature dan entitlement provider sebelum production.

### B1 CI tanpa container

**Root repo aplikasi frontend:** gunakan branch dan ruleset dari [A1/A4](server.md#jalur-a-server-siap), tetapi buat hanya caller berikut untuk Node.js. Asumsi root package.json, lockfile package manager yang dipilih, scripts lint/test/build dan `__NODE_VERSION__` yang dipilih sesuai source/provider. Jika frontend berada di subdirectory, sesuaikan working-directory. Jangan gunakan Dockerfile/OCI credentials/shared SSH untuk frontend non-container. Untuk Go/Java sesuaikan language job dan aggregate dependencies.

```yaml
name: Continuous Integration
on:
  pull_request:
    branches: [main]
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  frontend:
    name: Frontend
    uses: Rizz404/platform-workflows/.github/workflows/ci-node.yaml@__PLATFORM_SHA__
    with:
      node-version: '__NODE_VERSION__'
      package-manager: __NODE_PACKAGE_MANAGER__
      package-manager-version: '__NODE_PACKAGE_MANAGER_VERSION__'
      working-directory: .
      run-lint: true
      run-tests: true
  security:
    name: Source Security
    uses: Rizz404/platform-workflows/.github/workflows/source-security.yaml@__PLATFORM_SHA__
  test:
    name: Build and Test
    needs: [frontend, security]
    if: ${{ always() }}
    runs-on: ubuntu-24.04
    permissions: {}
    steps:
      - name: Verify required checks
        env:
          FRONTEND_RESULT: ${{ needs.frontend.result }}
          SECURITY_RESULT: ${{ needs.security.result }}
        run: |
          test "$FRONTEND_RESULT" = success
          test "$SECURITY_RESULT" = success
```

Set `Build and Test` sebagai required check dari run aktual, main protected dan strict up-to-date. Gunakan Dependabot ecosystem yang relevan saja. Commit/PR sesuai A4; jangan merge jika existing provider auto-promote belum di-hold/gated. Expected CI main/PR lulus; provider build adalah artifact terpisah, samakan runtime, lockfile dan build contract. Tidak perlu `platform-infra` atau Docker Hub.

### B2 Native deployment Vercel

1. Pada project Vercel terisolasi, hubungkan repository, atur production branch main, root/build/install/runtime sesuai source. Pisahkan preview dan production secrets.
2. Periksa apakah Deployment Checks tersedia pada plan/project. Atur GitHub-backed check `Build and Test` dari exact main commit, bukan status Vercel itu sendiri. Jika fitur tidak ada, pilih B3 atau manual staged promotion. Branch protection PR saja tidak menahan provider production promotion.
3. Uji PR preview, main sukses, main check gagal/cancelled/hilang, dan provider build gagal. Domain production hanya berpindah pada candidate ready dan check exact commit lulus. Negative test hanya di project lab, jangan merge broken code pada live site.
4. Setelah pilot lulus, terapkan ke project production; satu deployment authority. Verifikasi deployment SHA, public URL dan business/API integration. Uji rollback provider ke deployment compatible sebelumnya; bukan rollback DB.

Dokumentasi provider: [Git integration](https://vercel.com/docs/git/vercel-for-github), [Deployment Checks](https://vercel.com/docs/deployment-checks), [rollback](https://vercel.com/docs/deployments/rollback-production). Feature/entitlement dan dashboard live belum diperiksa ulang pada revisi ini.

### B3 Custom provider deployment

Gunakan hanya jika native gate tidak cukup. Buat job deploy setelah aggregate main success, environment production main-only, scoped token, serialisasi deployment, exact revision, candidate verification, stale protection dan recovery. Nonaktifkan native auto-deploy pada scope yang dikelola custom setelah pilot aman. Untuk Vercel, pin CLI dan lockfile; review `vercel.json` git deployment configuration serta credential `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`, `VERCEL_TOKEN` di environment. Prebuilt tidak selalu kompatibel dengan framework yang mengandalkan build-time provider vars.

Urutan ilustratif di runner Bash setelah npm ci dan gate (bukan adapter lengkap yang siap production):

```bash
npx --no-install vercel pull --yes --environment=production --token="$VERCEL_TOKEN"
npx --no-install vercel build --prod --token="$VERCEL_TOKEN"
npx --no-install vercel deploy --prebuilt --prod --skip-domain --token="$VERCEL_TOKEN" > deployment-url.txt
```

Verifikasi exact project/candidate/commit, READY, authenticated smoke dan current main sebelum promote. Jangan mematikan deployment protection untuk smoke. Setelah semua checks:

```bash
npx --no-install vercel promote "$(cat deployment-url.txt)" --token="$VERCEL_TOKEN"
```

Verifikasi public URL, deployment ID dan recovery path. Timeout perlu status reconciliation, bukan retry otomatis. Untuk Railway/Render/Fly.io, review artifact format, trigger, migration, credentials, health, same-artifact promotion dan rollback sesuai provider. Jangan memalsukan OCI deployment records untuk non-OCI provider. Referensi [CLI build](https://vercel.com/docs/cli/build), [CLI deployment](https://vercel.com/docs/cli/deploying-from-cli), [promotion](https://vercel.com/docs/cli/promote). Belum ada generic provider adapter dalam stable library.
