# Arsitektur

## Gambaran umum

```mermaid
flowchart TD
    Dev[Developer] -->|pull request, push| App[Repository aplikasi: ci.yaml]
    App -->|workflow_call, pin SHA| PW[Platform Workflows]
    PW --> Hub[(Docker Hub / ghcr.io)]
    PW --> Rel[(Draft GitHub release: APK)]
    PW --> Att[(Artifact attestation)]
    PW -->|SSH forced command| Host[Host: runtime dari platform-infra]
    Host --> Hub
    PW -->|pull request| Infra[Repository platform-infra]
```

Deployment dijalankan runtime terbatas di host, yang dipasang oleh [platform-infra](https://github.com/Rizz404/platform-infra). Verifikasi rilis dan deployment tidak pernah menjalankan source code caller; script tepercaya di-checkout dari repository ini pada commit workflow itu sendiri (`job.workflow_sha`).

## Komponen

| Komponen | Tanggung jawab | Lokasi |
|---|---|---|
| Language CI | Install frozen, lint, test, build, audit | [`ci-*.yaml`](../.github/workflows/), [`dotnet.py`](../scripts/ci/dotnet.py) |
| Rilis Android | APK bertanda tangan sebagai draft release | [`release-flutter.yaml`](../.github/workflows/release-flutter.yaml), [`flutter_release.py`](../scripts/mobile/flutter_release.py) |
| Source security | Secret dan dependency scan | [`source-security.yaml`](../.github/workflows/source-security.yaml) |
| Classifier | Menentukan yang boleh dilewati | [`pr-plan.yaml`](../.github/workflows/pr-plan.yaml), [`plan.py`](../scripts/ci/plan.py) |
| Gate | Required check tunggal | [`ci-gate.yaml`](../.github/workflows/ci-gate.yaml) |
| Container | Build, scan, smoke test, publish | [`container-build.yaml`](../.github/workflows/container-build.yaml), [`check-nonroot.sh`](../scripts/release/check-nonroot.sh) |
| Release | Attestation dan metadata | [`container-release.yaml`](../.github/workflows/container-release.yaml), [`release.py`](../scripts/release/release.py) |
| Release private | `ghcr.io` dan metadata bukti GitHub run | [`container-release-private.yaml`](../.github/workflows/container-release-private.yaml) |
| Delivery | Policy, staging, production | [`delivery.yaml`](../.github/workflows/delivery.yaml), [`deploy.yaml`](../.github/workflows/deploy.yaml) |
| Verifier | Cek rilis sebelum deploy | [`verify.py`](../scripts/release/verify.py) |
| Record | Pull request bukti deployment | [`record.py`](../scripts/release/record.py) |
| Retry | Membedakan gangguan dari kegagalan | [`transient.py`](../scripts/ci/transient.py), [`ssh-request.sh`](../scripts/release/ssh-request.sh) |

Input dan output tiap workflow ada di [API.md](API.md).

## Alur utama

### Klasifikasi perubahan

`plan.py` konservatif: bila ragu, semua dijalankan.

Validasi container di pull request hanya boleh dilewati bila setiap perubahan adalah modifikasi (`M`) pada path yang cocok dengan `fast-paths`. File yang ditambah, dihapus, di-rename, atau berubah mode, path terkait migration, schema, konfigurasi, security, auth, Docker, Compose, atau dependency manifest, dan error klasifikasi selalu memaksa validasi penuh. `force-full: true` mematikan jalur ini.

Jadikan job yang memanggil `ci-gate.yaml` sebagai required status check. Jangan mewajibkan job container yang bisa di-skip. Repository tanpa container mengirim `container-required: none`; gate gagal bila `container-result` yang dikirim berisi selain kosong atau `skipped`. Gate tidak bisa melihat job container yang hasilnya tidak diteruskan.

### Perubahan non-app

`non-app-paths` adalah JSON array regex (full match pada path repository). Bila semua perubahan cocok, `app-changed` bernilai `false`: test, dependency scan, container, dan delivery dilewati, sedangkan plan, secret scan, dan gate tetap berjalan.

- `app-changed=true` untuk hal lain: default `[]`, `force-full: true`, path di luar daftar, symlink, submodule, perubahan mode, workflow, Dockerfile, `.dockerignore`, `.gitignore`, `.gitattributes`, file Compose, dependency manifest, JSON tidak valid, atau error.
- Pada pull request, merge commit dibandingkan dengan base.
- Pada push ke `main`, setiap commit first-parent sejak `baseline-job` terakhir yang sukses diperiksa, sehingga rilis yang gagal tidak terlewat. Repository tanpa delivery mengisi `baseline-job` dengan job yang membuktikan commit sudah divalidasi. Nilainya boleh JSON array; semua job harus sukses dalam satu run. Hanya 100 job pertama per run yang dibaca, sehingga job di luar itu membuat baseline lebih lama, bukan lebih baru.
- "Re-run all jobs" di `main` selalu menjalankan semuanya; pakai ini untuk men-deploy ulang head setelah run yang di-skip.
- Production yang sudah di-rollback tetap di rilis lama: merge non-app berikutnya tidak men-deploy.

Job plan butuh `contents: read` dan `actions: read` serta harus berjalan di pull request dan push. Lewati di dalam reusable workflow dengan `skip` (`ci-*.yaml`) dan `secrets-only` (`source-security.yaml`), jangan dengan `if` pada job pemanggil karena nama required check akan hilang. Teruskan `app-changed` ke `ci-gate.yaml`. Jangan pakai trigger `paths` atau `paths-ignore`, karena required check akan tertahan pending. Untuk mematikan, set `force-full: true`.

### Rilis dan verifikasi

Pada push ke `main`, `container-release.yaml` menghasilkan metadata JSON berisi repository, source SHA, referensi image dengan digest, identitas run, dan attestation ID.

Sebelum `stage`, `promote`, atau `direct`, `verify.py` memastikan:

- run rilis berasal dari `.github/workflows/ci.yaml` milik caller di `main` dan workflow ID-nya terdaftar;
- setiap job di `CD_REQUIRED_JOBS` sukses (daftarnya harus memuat job `Release metadata`);
- artifact metadata sama dengan isi request;
- image repository dan signed provenance cocok dengan run tersebut;
- source SHA masih head `main`.

`release-evidence: github-run` mengganti signed provenance untuk repository private. Metadata memakai schema version 2 (memuat `application`, tanpa attestation ID), dan caller yang menentukan schema yang diharapkan sehingga keduanya tidak bisa saling menggantikan. Verifier mensyaratkan: repository private; image `ghcr.io` milik owner; run memakai `container-release-private.yaml` pada SHA yang sama dengan workflow deployment; job build dan metadata aplikasi itu ada di `required-jobs` dan berjalan di runner GitHub-hosted. Semua nilai diambil dari input caller, bukan repository variable. Jaminannya lebih lemah: tidak ada tanda tangan yang mengikat digest ke run.

### Rilis Android

`release-flutter.yaml` punya tiga job: analyze dan test tanpa secret, build dan verifikasi APK, lalu draft release (satu-satunya job dengan `contents: write`). Job build memastikan tag masih menunjuk commit yang dites, tidak memakai cache SDK atau pub, dan menghapus keystore serta `.env`. Job release mengecek ulang tag dan checksum. Publikasi release dilakukan manual.

### Deployment dan record

`delivery.yaml` memanggil `deploy.yaml` untuk staging lalu production. Host membalas dengan status `verified`, yang dicocokkan dengan rilis yang dikirim. Bila `records: true`, `record.py` memperbarui manifest di repository infrastruktur lewat branch `bot/deploy-<app>-<environment>`, menunggu checks, lalu squash merge. Sequence yang lebih lama ditolak.

### Gangguan layanan pihak ketiga

`transient.py` mengulang sampai tiga percobaan. Sebuah percobaan dianggap gangguan hanya bila output cocok dengan error jaringan (timeout, connection refused atau reset, DNS, HTTP 429 atau 5xx) atau melewati batas waktu. Selain itu, termasuk temuan nyata, exit code asli dipertahankan dan tidak diulang.

| Langkah | Bila layanan tetap tidak terjangkau |
|---|---|
| `npm`/`bun`/`pnpm`/`yarn audit`, `composer audit`, `govulncheck`, audit NuGet | Dilewati dengan `::warning::` dan catatan di job summary |
| Trivy dependency dan image vulnerability scan | Memakai database cache; dilewati dengan warning hanya bila tidak ada database sama sekali |
| Trivy secret scan | Tidak butuh database, jadi tidak terpengaruh |
| Install dependency (termasuk `composer install`, `dotnet restore`, `flutter pub get`), `go mod download` di `ci-go`, pull image SQL Server, download native test library, `docker push` | Gagal setelah retry |
| SSH ke host | Diulang hanya bila koneksi TCP tidak pernah terbentuk; koneksi putus, error autentikasi, atau kegagalan di host tidak diulang |
| Attestation (Sigstore) | Gagal setelah retry, karena `verify.py` mewajibkannya |

Run hijau dengan warning `skipped` berarti pemeriksaan itu tidak berjalan.

## Struktur folder

```text
.github/workflows/   Reusable workflow dan validasi repository ini
docs/                Dokumentasi
examples/            Caller workflow siap salin
scripts/ci/          Classifier, retry helper, persiapan database Trivy, test
scripts/release/     Metadata rilis, verifikasi, record, SSH request, cek non-root, test
scripts/mobile/      Verifikasi rilis Flutter Android dan test
tests/fixtures/      Fixture Go, Node.js (npm, Bun, pnpm, Yarn), Java, PHP, .NET, Flutter, dan Compose
```

## Data dan penyimpanan

Repository ini tidak punya database. Yang tersimpan di GitHub: artifact `release-metadata-<run>-<attempt>` dan `container-security-<run>` (retensi 30 hari; keduanya memuat slug bila `application` diisi), artifact Flutter (7 hari), draft release APK, cache build, dan cache database Trivy. State deployment disimpan di host, record-nya di repository infrastruktur.

## Layanan eksternal

Docker Hub dan `ghcr.io` (publish dan pull image), Sigstore lewat `actions/attest`, database Trivy, registry package tiap bahasa, Tailscale (opsional), dan GitHub API. Perilaku saat gagal ada di tabel di atas.

## Keamanan

- Action pihak ketiga dipin ke commit SHA; Dependabot memperbaruinya tiap minggu.
- Checkout caller memakai `persist-credentials: false`.
- Secret scan di `source-security`, `container-build`, dan `image-scan` berjalan sebelum script platform di-checkout agar file caller tidak bisa bersembunyi di path itu.
- SSH memakai forced command di sisi host, `StrictHostKeyChecking=yes`, dan known hosts yang dikirim sebagai secret.
- Token GitHub App untuk record dibatasi ke satu repository infrastruktur dengan izin contents dan pull requests.

Lihat juga [SECURITY.md](../SECURITY.md).

## Batasan yang diketahui

- Image hanya `linux/amd64`. Attestation hanya untuk image Docker Hub; rilis `ghcr.io` hanya untuk repository private dan tidak bertanda tangan.
- Selain `pr-plan.yaml`, `source-security.yaml`, dan `ci-gate.yaml`, semua workflow hanya berjalan di runner GitHub.
- Kode `platform-infra` menerima metadata schema version 2 dan image `ghcr.io` bila `release_evidence: "github-run"` diset di host. Apakah versi itu sudah dipasang dan diuji di host tidak bisa diverifikasi.
- Perilaku di host (backup, health check, pemulihan image, flash `direct`) ada di `platform-infra` dan tidak bisa diverifikasi dari repository ini.
- Dependency pnpm, Yarn, dan Composer tidak di-cache antar run.
- `record.py` bisa menunggu dua kali 10 menit pada kondisi gagal, sedangkan timeout job-nya 15 menit.

## Menjaga dokumen tetap sinkron

| Perubahan | Perbarui |
|---|---|
| Input, secret, output, permission workflow | [API.md](API.md), `examples/phase16/` |
| Klasifikasi, verifikasi, retry | Dokumen ini |
| Konfigurasi atau langkah caller | [GUIDE.md](GUIDE.md) |
| Kontrak installer atau host | [DEPLOYMENT.md](DEPLOYMENT.md), [OPERATIONS.md](OPERATIONS.md) |
| Fitur baru atau rilis | [PRD.md](PRD.md), [CHANGELOG.md](../CHANGELOG.md) |
| Test atau regression | [TESTING.md](TESTING.md) |
