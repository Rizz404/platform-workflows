# Platform Workflows

Reusable GitHub Actions workflows yang menyediakan satu pipeline CI/CD bersama untuk repository aplikasi: validasi bahasa, security scan, build dan rilis container, signed provenance, deployment, rollback, dan sinkronisasi deployment record.

Repository aplikasi memanggilnya lewat `workflow_call` dan tetap bertanggung jawab atas kode, test, dependency, Dockerfile, health endpoint, dan konfigurasi runtime-nya sendiri.

## Fitur utama

- CI untuk Go, Node.js (npm, Bun, pnpm, Yarn 4), Java (Maven), PHP (Composer), .NET, dan Flutter, dengan atau tanpa container.
- Rilis APK Android bertanda tangan sebagai draft GitHub release.
- Trivy secret scan dan dependency scan.
- Build image, scan, SBOM, smoke test (standalone atau Compose), publish ke Docker Hub, dan attestation.
- Rilis repository private ke `ghcr.io` tanpa attestation, dengan bukti GitHub run yang lebih lemah.
- Satu required check yang fail-closed, serta opsi melewati test dan delivery untuk perubahan non-app.
- Delivery `ci-only`, `manual`, atau `automatic` ke staging dan production lewat SSH terbatas, dengan rollback.
- Deployment record lewat pull request terproteksi di repository infrastruktur.
- Flash release opt-in langsung ke production untuk kondisi mendesak.

## Tech stack

| Bagian | Teknologi |
|---|---|
| Pipeline | GitHub Actions (`workflow_call`) |
| Script | Python 3 (standard library), Bash |
| Container dan security | Docker Buildx, Trivy, `actions/attest` |
| Registry | Docker Hub; `ghcr.io` untuk repository private |
| Deployment | SSH forced command ke runtime Docker Compose dari `platform-infra` |

## Cara kerja

```mermaid
flowchart LR
    A[ci.yaml aplikasi] --> P[pr-plan]
    P --> L[ci-go / node / java / php / dotnet / flutter]
    P --> S[source-security]
    L --> C[container-release / -private]
    S --> C
    C --> G[ci-gate]
    G --> D[delivery]
    D --> E[deploy: staging lalu production]
    E --> R[deployment-record]
```

Rilis APK Android memakai jalur sendiri (`release-flutter`). Detailnya ada di [Arsitektur](docs/ARCHITECTURE.md).

## Implementing CI/CD From This Repository

Mulai dari sini bila diminta "implement CI/CD from platform-workflows", baik lewat URL repository maupun clone lokal. Permintaan menyebut aplikasi yang dikerjakan; bila tidak, pakai project saat ini. Jangan mengubah repository ini.

**Tanyakan dulu sebelum mengimplementasikan.** Setiap aplikasi berbeda.

1. **Periksa, read-only.** Bandingkan clone repository ini dengan `origin/main` karena bisa jadi usang. Di aplikasi, periksa stack dan versi, lockfile, test, Dockerfile, health endpoint, database, workflow, dan deployment yang sudah ada.
2. **Pilih jalur** di [Panduan pemakaian](docs/GUIDE.md#memilih-jalur) dan baca hanya bagian itu.
3. **Laporkan dan tanyakan.** Rangkum temuan, perbedaan dengan template, dan yang tidak didukung. Lalu tanyakan yang tidak terjawab oleh repository: jalur deployment, host, domain, port, delivery policy, deployment record, registry dan image name, CI atau data production yang harus dipertahankan, serta prasyarat yang kurang. Beri rekomendasi untuk tiap pertanyaan. Jangan meminta nilai secret lewat chat.
4. **Ajukan rencana** berisi file yang diubah dan langkah manual pemilik. Tunggu persetujuan eksplisit.
5. **Kerjakan bertahap** di branch baru, mulai dengan `policy: ci-only`, `records: false`, dan `force-full: true`. Salin caller dari [`examples/phase16/`](examples/phase16/README.md) dan ganti `__PLATFORM_SHA__` dengan commit SHA [rilis stabil terbaru](docs/GUIDE.md#versi-platform).
6. **Tanyakan lagi** sebelum push, pull request, merge, perubahan settings atau secret, perubahan server, dan deployment production, kecuali sudah tercakup rencana. Bila ada yang berbeda dari dokumen, berhenti dan tanyakan.

Bila dokumen berbeda dengan workflow atau contoh di repository ini, workflow dan contoh yang benar.

## Memulai

### Prasyarat

- Repository aplikasi di GitHub dengan branch `main`, test, dan lockfile.
- Untuk container: Dockerfile, user non-root, dan health endpoint.
- Untuk publish: akun Docker Hub, atau `ghcr.io` untuk repository private.
- Untuk delivery: host yang sudah disiapkan lewat [setup server](docs/DEPLOYMENT.md) dan akses `platform-infra`.

### Instalasi

Tidak ada yang dipasang. Salin caller yang sesuai dari [`examples/phase16/`](examples/phase16/README.md) ke `.github/workflows/`, ganti `__PLATFORM_SHA__`, dan sesuaikan nilai contohnya.

### Menjalankan

Buka pull request untuk menjalankan CI. Delivery hanya berjalan pada push ke `main`. Langkah lengkapnya ada di [Panduan pemakaian](docs/GUIDE.md).

## Pengujian

```sh
python3 -m unittest discover -s scripts/release -p 'test_*.py' -v
python3 -m unittest discover -s scripts/ci -p 'test_*.py' -v
python3 -m unittest discover -s scripts/mobile -p 'test_*.py' -v
```

actionlint dan regression workflow ada di [Pengujian](docs/TESTING.md).

## Dokumentasi

| Dokumen | Kapan dibaca |
|---|---|
| [Panduan pemakaian](docs/GUIDE.md) | Memasang pipeline di aplikasi |
| [Referensi workflow](docs/API.md) | Input, secret, output, dan permission |
| [Arsitektur](docs/ARCHITECTURE.md) | Cara kerja dan batasan |
| [Deployment](docs/DEPLOYMENT.md) | Menyiapkan server |
| [Operasi](docs/OPERATIONS.md) | Rollback, pemulihan, maintenance |
| [Pengujian](docs/TESTING.md) | Menguji perubahan di repository ini |
| [PRD](docs/PRD.md) | Status fitur |
| [Studi kasus](docs/CASE-STUDY.md) | Tantangan teknis |
| [Keputusan teknis](docs/DECISIONS.md) | Alasan desain |
| [Changelog](CHANGELOG.md) | Perubahan per versi |
| [Security](SECURITY.md) | Melaporkan celah keamanan |

## Status

Aktif, versi `0.x` (rilis terakhir di changelog: v0.15.0). Batasan penting: image hanya `linux/amd64`, attestation hanya untuk image Docker Hub (rilis `ghcr.io` tidak bertanda tangan), dan jalur server butuh repository private [platform-infra](https://github.com/Rizz404/platform-infra).

Repository terkait: [lrc-translate](https://github.com/Rizz404/lrc-translate), [portfolio-api](https://github.com/Rizz404/portfolio-api), [inventory-api](https://github.com/Rizz404/inventory-api), [inventory-web](https://github.com/Rizz404/inventory-web), [platform-serverless-lab](https://github.com/Rizz404/platform-serverless-lab), dan [centralized-monitoring-deployment](https://github.com/Rizz404/centralized-monitoring-deployment).
