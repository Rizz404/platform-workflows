# Contoh caller

Titik masuk CI/CD untuk aplikasi yang memakai platform ini. Salin ke `.github/workflows/` lalu ikuti [panduan pemakaian](../../docs/GUIDE.md).

| File | Kegunaan |
|---|---|
| [go-node-ci.yaml](go-node-ci.yaml) | CI Go dan Node.js |
| [java-ci.yaml](java-ci.yaml) | CI Java (Maven) |
| [php-ci.yaml](php-ci.yaml) | CI PHP (Composer) dan Node.js |
| [dotnet-ci.yaml](dotnet-ci.yaml) | CI .NET |
| [ci-only.yaml](ci-only.yaml) | CI tanpa container dan delivery |
| [flutter-ci.yaml](flutter-ci.yaml) | CI Flutter |
| [flutter-release.yaml](flutter-release.yaml) | Rilis APK Android |
| [deploy-production.yaml](deploy-production.yaml) | Promosi production manual |
| [rollback-production.yaml](rollback-production.yaml) | Rollback production |
| [sync-deployment-record.yaml](sync-deployment-record.yaml) | Rekonsiliasi deployment record |

## Prasyarat aplikasi

Bagian di bawah berlaku untuk aplikasi dengan container. Untuk tanpa container, Flutter, dan repository private, lihat [panduan pemakaian](../../docs/GUIDE.md).

- Instalasi dependency reproducible dengan lockfile.
- Test otomatis dan validasi sesuai bahasa.
- Image container yang kompatibel dengan Docker/Podman, runtime non-root, dan identitas storage stabil.
- Endpoint health dan smoke bisnis.
- Kontrak konfigurasi runtime dan environment yang eksplisit.

## Onboarding awal

1. Salin contoh CI ke `.github/workflows/ci.yaml`.
2. Sesuaikan versi bahasa, working directory, image repository, port, dan health path. Nama image di contoh hanya ilustrasi.
3. Pasang credential registry.
4. Pakai commit SHA platform yang sama di semua caller.
5. Biarkan `force-full: true`, `fast-paths` dan `non-app-paths` kosong, `policy: ci-only`, dan records mati.
6. Buka pull request, pastikan semua job wajib lulus, lalu daftarkan required check.
7. Merge dan verifikasi image serta provenance yang di-publish.

Repository tanpa entitlement artifact attestation memakai `container-build.yaml` untuk CI saja; repository private bisa memakai [jalur tanpa attestation](../../docs/GUIDE.md#repository-private-tanpa-attestation).

## Onboarding deployment

1. Siapkan layout aplikasi lewat `platform-infra`.
2. Daftarkan Compose, environment, dan konfigurasi target tepercaya.
3. Pasang SSH credential deployment yang scoped.
4. Daftarkan variable repository, image, dan required job.
5. Aktifkan policy `manual`, validasi staging otomatis serta backup dan recovery.
6. Lakukan promosi production terkontrol.
7. Aktifkan `automatic` hanya setelah acceptance.

Jangan menyalin credential production atau identitas storage dari aplikasi lain.

## Deployment record

Daftarkan manifest tepercaya di repository infrastruktur berisi `deployment_image`, `deployment_revision`, dan `deployment_sequence`. Isi environment `deployment-records` dengan credential GitHub App dan variable aplikasi. Aktifkan records hanya setelah manifest terdaftar dan validasi pull request terproteksi berjalan.

## Upgrade platform

Pakai satu commit SHA yang sudah direview di semua caller rilis dan delivery. Pertahankan nama required check, cakupan security, smoke test, dan kontrak runtime. Rilis aplikasi biasa tidak butuh pembaruan SHA, digest, atau metadata secara manual.
