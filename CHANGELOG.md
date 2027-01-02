# Changelog

Versi mengikuti tag Git. Caller memakai commit SHA dari tag, lihat [GUIDE.md](docs/GUIDE.md#versi-platform).

## v0.15.0 - 2027-01-02
### Ditambahkan
- `ci-dotnet.yaml` (restore terkunci, format, build, test dengan SQL Server opsional, audit NuGet) dan `ci-flutter.yaml`.
- `release-flutter.yaml` untuk APK Android bertanda tangan sebagai draft GitHub release.
- `container-release-private.yaml`: rilis repository private ke `ghcr.io` dengan bukti GitHub run, tanpa attestation.
- Input `application`, `image-repository`, `required-jobs`, dan `release-evidence` pada delivery, deployment, dan record agar satu repository private bisa merilis beberapa aplikasi; `application` pada `rollback.yaml`.
- Input `application`, `build-args`, dan `smoke-without-shell` pada `container-build.yaml`.
- Input `race` pada `ci-go.yaml`, `runner` pada `pr-plan.yaml` dan `ci-gate.yaml`, `container-required: none` pada gate, dan beberapa `baseline-job` sekaligus.
- Contoh caller `ci-only.yaml`, `dotnet-ci.yaml`, `flutter-ci.yaml`, dan `flutter-release.yaml`.

### Diubah
- `image-scan.yaml` menolak image `ghcr.io` dari repository private.
- File solution dan konfigurasi NuGet/.NET tambahan dianggap dependency manifest, sehingga memaksa validasi penuh.

## v0.14.1 - 2026-12-29
### Diperbaiki
- `image-scan.yaml` menghormati `.trivyignore` milik caller.

## v0.14.0 - 2026-12-29
### Ditambahkan
- Input `go-version` dan `go-binaries` untuk mengompilasi Go di runner, sehingga cache dependency terpakai antar run.

## v0.13.0 - 2026-12-29
### Ditambahkan
- Flash release opt-in langsung ke production, dengan `image-scan.yaml` untuk scan susulan.

## v0.12.1 - 2026-12-28
### Diubah
- Source security di self-hosted runner tidak mengunduh ulang Trivy yang sudah terpasang.

## v0.12.0 - 2026-12-28
### Ditambahkan
- Input `runner` pada `source-security.yaml`.

## v0.11.0 - 2026-12-24
### Ditambahkan
- `ci-php.yaml` untuk project Composer, beserta contoh `php-ci.yaml`.
- Panduan onboarding server, PaaS, CI-only, penyesuaian stack, dan setup server.

## v0.10.0 - 2026-12-24
### Ditambahkan
- Perubahan non-app melewati test, container, dan delivery lewat `non-app-paths`, dengan input `skip` dan `secrets-only`.

Didahului `v0.10.0-rc.1` pada commit yang sama.

## v0.9.0 - 2026-12-24
### Diubah
- Panggilan ke layanan pihak ketiga diulang; audit yang tidak terjangkau dilewati dengan warning.
- Request SSH diulang hanya bila host tidak pernah terhubung.

### Keamanan
- Image fixture regression yang rentan diperbarui.

## v0.8.2 - 2026-12-15
### Ditambahkan
- Fallback ke host publik bila tailnet tidak tersedia.

## v0.8.1 - 2026-12-14
### Ditambahkan
- Deployment SSH lewat Tailscale (opsional). Caller deployment butuh `id-token: write`.

## v0.8.0 - 2026-12-09
### Ditambahkan
- Dukungan Bun, pnpm, dan Yarn 4 di `ci-node.yaml`.

## v0.7.1 - 2026-12-07
### Diperbaiki
- Merge deployment record diulang setelah ada perubahan bersamaan di repository infrastruktur.

## v0.7.0 - 2026-12-06
Didahului `rc.1` sampai `rc.4` (2026-12-02 sampai 2026-12-05).

### Ditambahkan
- Release metadata otomatis.
- Source security, PR plan, CI gate, delivery, deploy, rollback, dan deployment record.
- Contoh caller di `examples/phase16/`.

### Diperbaiki
- Environment secret diteruskan ke deployment dan record; SSH key divalidasi sebelum dipakai.

## v0.6.0 - 2026-12-01
### Ditambahkan
- `container-release.yaml` dengan signed build provenance.

## v0.5.0 - 2026-11-30
### Ditambahkan
- Validasi actionlint dan regression fixture.

## v0.4.1 - 2026-11-29
### Diperbaiki
- Mode smoke test dipilih sebelum image di-publish.

## v0.4.0 - 2026-11-29
### Ditambahkan
- Smoke test dengan dependency Compose.

## v0.3.0 - 2026-11-29
### Ditambahkan
- `ci-java.yaml` untuk Maven.

## v0.2.1 - 2026-11-27
### Diperbaiki
- Output image tidak lagi ter-mask oleh registry username.

## v0.2.0 - 2026-11-27
### Ditambahkan
- Build container dan security scan.

## v0.1.0 - 2026-11-27
### Ditambahkan
- Reusable CI untuk Go dan Node.js.
