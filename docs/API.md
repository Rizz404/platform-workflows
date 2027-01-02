# Referensi reusable workflow

Semua workflow dipanggil dengan `uses: Rizz404/platform-workflows/.github/workflows/<file>@<commit SHA>`. Isi tabel diambil dari YAML di [`.github/workflows/`](../.github/workflows/). Cara memakainya ada di [GUIDE.md](GUIDE.md).

Permission di bawah adalah yang harus diberikan job pemanggil. Workflow yang dipanggil tidak bisa mendapat permission lebih dari itu.

- [ci-go](#ci-goyaml) · [ci-node](#ci-nodeyaml) · [ci-java](#ci-javayaml) · [ci-php](#ci-phpyaml)
- [source-security](#source-securityyaml) · [pr-plan](#pr-planyaml) · [ci-gate](#ci-gateyaml)
- [container-build](#container-buildyaml) · [container-release](#container-releaseyaml) · [image-scan](#image-scanyaml)
- [delivery](#deliveryyaml) · [deploy](#deployyaml) · [rollback](#rollbackyaml) · [deployment-record](#deployment-recordyaml)

Runner: semuanya `ubuntu-24.04`. Hanya `source-security.yaml` yang bisa diganti lewat input `runner`.

## ci-go.yaml

`go mod download`/`verify`, cek `gofmt`, `go vet`, `go test -cover`, `go build`, `govulncheck`, lalu `git diff --exit-code`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `go-version` | string | wajib | Versi toolchain |
| `working-directory` | string | `.` | Folder berisi `go.mod` |
| `skip` | boolean | `false` | Lewati tanpa mengubah nama check |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

## ci-node.yaml

Install frozen, `lint` dan `test` (opsional), `build`, audit severity high, lalu `git diff --exit-code`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `node-version` | string | wajib | Versi Node.js |
| `working-directory` | string | `.` | Folder berisi `package.json` |
| `package-manager` | string | `npm` | `npm`, `bun`, `pnpm`, atau `yarn` (4+) |
| `package-manager-version` | string | `""` | Versi exact `X.Y.Z`; wajib selain npm |
| `run-lint` | boolean | `true` | Jalankan script `lint` |
| `run-tests` | boolean | `true` | Jalankan script `test` |
| `skip` | boolean | `false` | Lewati tanpa mengubah nama check |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

## ci-java.yaml

`./mvnw -B -ntp verify` dengan Temurin dan Maven Wrapper, lalu `git diff --exit-code`. Audit dependency Java dikerjakan `source-security.yaml`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `java-version` | string | wajib | Versi JDK |
| `working-directory` | string | `.` | Folder berisi `pom.xml` |
| `skip` | boolean | `false` | Lewati tanpa mengubah nama check |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

## ci-php.yaml

Wajib ada `composer.lock`. Menjalankan `composer validate --strict`, install, persiapan `.env` bila ada `artisan` (butuh `.env.example`), build Vite opsional, script `lint` dan `test`, `composer audit`, lalu `git diff --exit-code`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `php-version` | string | wajib | Versi PHP |
| `extensions` | string | `""` | Extension tambahan, dipisah koma |
| `working-directory` | string | `.` | Folder berisi `composer.json` |
| `node-version` | string | `""` | Bila diisi: `npm ci` dan `npm run build` sebelum test |
| `run-lint` | boolean | `true` | Jalankan `composer run lint` |
| `run-tests` | boolean | `true` | Jalankan `composer run test` |
| `skip` | boolean | `false` | Lewati tanpa mengubah nama check |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

## source-security.yaml

Trivy 0.70.0: secret scan, lalu dependency scan (HIGH/CRITICAL, termasuk yang belum punya perbaikan).

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `secrets-only` | boolean | `false` | Hanya secret scan (perubahan non-app) |
| `runner` | string | `ubuntu-24.04` | Label `runs-on`; self-hosted hanya untuk repository private |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

Self-hosted runner butuh Linux dengan bash, git, curl, tar, dan python3; tidak butuh Docker atau sudo. Pasang Trivy versi di atas lebih dulu agar tidak diunduh.

## pr-plan.yaml

Mengklasifikasikan perubahan. Aturannya ada di [ARCHITECTURE.md](ARCHITECTURE.md#klasifikasi-perubahan).

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `fast-paths` | string | `[]` | JSON array regex; modifikasi pada path ini boleh melewati validasi container |
| `force-full` | boolean | `true` | Matikan semua jalur pintas |
| `non-app-paths` | string | `[]` | JSON array regex file yang tidak dibaca build, test, atau deploy |
| `baseline-job` | string | `Delivery / production / Deploy or recover` | Job yang harus sukses di run `main` sebelumnya |
| `flash-label` | string | `""` | Label PR untuk flash release; kosong berarti mati |

| Output | Isi |
|---|---|
| `container-required` | `true`/`false` |
| `app-changed` | `true`/`false` |
| `flash` | `true`/`false` |

Secret: tidak ada. Permission: `contents: read`; tambah `actions: read` untuk melewati perubahan non-app di `main`, dan `pull-requests: read` untuk flash release. Workflow ini sengaja tidak mendeklarasikan `permissions` agar caller lama tetap bisa start.

## ci-gate.yaml

Satu check agregat yang gagal bila ada hasil yang tidak sesuai.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `language-results` | string | wajib | JSON array hasil job bahasa |
| `security-result` | string | wajib | Hasil job security |
| `plan-result` | string | wajib | Hasil job plan |
| `container-required` | string | wajib | Output `pr-plan.yaml` |
| `container-result` | string | wajib | Hasil job container |
| `app-changed` | string | `""` | Hanya `false` yang mengizinkan test dan container di-skip |

Secret: tidak ada. Output: tidak ada. Permission: tidak ada (`permissions: {}`).

## container-build.yaml

Buildx `linux/amd64`, secret scan repository, Trivy image scan, CycloneDX SBOM (tidak pada pull request), smoke test, dan publish. Tag: `<image-name>:<commit SHA>`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `image-name` | string | wajib | Nama image |
| `registry-username` | string | `""` | Username Docker Hub |
| `context` | string | `.` | Build context |
| `dockerfile` | string | `Dockerfile` | Path Dockerfile |
| `container-port` | number | `8080` | Port yang dites |
| `health-path` | string | `/api/health` | Path health |
| `smoke-env` | string | `""` | Env untuk smoke test standalone |
| `smoke-compose-file` | string | `""` | File Compose smoke test di repository caller; menggantikan mode standalone |
| `publish` | boolean | `false` | Publish, hanya berlaku pada push ke `main` |
| `go-version` | string | `""` | Toolchain untuk `go-binaries`; samakan dengan Dockerfile |
| `go-binaries` | string | `""` | JSON nama binary ke package; dikompilasi di runner |
| `flash` | boolean | `false` | Lewati image scan, SBOM, dan smoke test |

Secret: `registry-token` (opsional).

| Output | Isi |
|---|---|
| `image-tag` | Tag image |
| `image-digest` | `<image-name>@sha256:...`, hanya bila di-publish |

Permission: `contents: read`.

Smoke test mensyaratkan proses di container bukan root. Pada mode Compose, service harus bernama `app`, memakai `APP_IMAGE`, dan port-nya di-publish ke `127.0.0.1`.

Dengan `go-binaries`, misalnya `'{"main":"./app/main.go"}'`, Dockerfile menyalin binary dari stage bernama `binaries`. Di CI stage itu diganti hasil kompilasi runner; `docker build` lokal tetap mengompilasi di dalam image. Package di-resolve dari `context`, yang harus berisi `go.mod`.

## container-release.yaml

`container-build.yaml` ditambah attestation dan release metadata. Input dan secret sama dengan `container-build.yaml`.

| Output | Isi |
|---|---|
| `image-tag`, `image-digest` | Sama dengan `container-build.yaml` |
| `attestation-id` | ID provenance |
| `metadata` | JSON release metadata (schema version 1) |

Attestation dan metadata hanya berjalan pada push ke `main` dengan `publish: true`, dan `image-name` harus diawali `docker.io/`.

Permission: `contents: read`, `id-token: write`, `attestations: write`.

## image-scan.yaml

Secret scan dan vulnerability scan (HIGH/CRITICAL) pada image yang sudah di-publish, untuk pemeriksaan yang dilewati flash release. `.trivyignore` milik caller berlaku. Tidak ada login registry, jadi image harus bisa dibaca publik.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `image` | string | wajib | Referensi image dengan digest |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

## delivery.yaml

Menerapkan delivery policy. Staging dan production hanya berjalan pada push ke `main`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `policy` | string | `ci-only` | `ci-only`, `manual`, atau `automatic` |
| `metadata` | string | wajib | Output `metadata` dari `container-release.yaml` |
| `records` | boolean | `false` | Tulis deployment record |
| `flash` | boolean | `false` | Langsung ke production; hanya dengan `automatic` |

Secret (semua opsional): `CD_SSH_KEY`, `CD_KNOWN_HOSTS`, `CD_APP_PRIVATE_KEY`. Output: tidak ada.

Permission: `contents: read`, `actions: read`, `attestations: read`, `id-token: write`.

## deploy.yaml

Memverifikasi rilis di runner, lalu mengirim satu request ke host lewat SSH. Berjalan hanya di `main`, pada event `push` atau `workflow_dispatch`, dalam environment bernama sama dengan `target`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `operation` | string | wajib | `stage`, `promote`, `direct`, `rollback`, atau `status` |
| `target` | string | wajib | `staging` atau `production` |
| `metadata` | string | `""` | Wajib untuk `stage`, `promote`, `direct`; kosong untuk lainnya |

Kombinasi yang diterima: `staging` dengan `stage`/`status`; `production` dengan `promote`/`direct`/`rollback`/`status`.

Secret wajib: `CD_SSH_KEY`, `CD_KNOWN_HOSTS`.

Output: `evidence`, JSON status terverifikasi dari host.

Variable: `CD_APPLICATION`, `CD_HOST`, `CD_PORT`, `CD_IMAGE_REPOSITORY`, `CD_REQUIRED_JOBS`, `CD_RELEASE_WORKFLOW_ID`, opsional `CD_TS_CLIENT_ID`, `CD_TS_AUDIENCE`, `CD_TS_HOST`.

Permission: `contents: read`, `actions: read`, `attestations: read`, `id-token: write`.

## rollback.yaml

Rollback production ke rilis terverifikasi sebelumnya. Hanya lewat `workflow_dispatch` di `main`.

Input: tidak ada. Secret wajib: `CD_SSH_KEY`, `CD_KNOWN_HOSTS`. Output: `evidence`.

Permission: `contents: read`, `actions: read`, `attestations: read`, `id-token: write`.

## deployment-record.yaml

Membuka dan me-merge pull request di repository infrastruktur untuk memperbarui `deployments/<app>/<environment>.yaml`. Berjalan di environment `deployment-records`, hanya di `main` pada `push` atau `workflow_dispatch`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `evidence` | string | wajib | Output `evidence` dari deploy atau rollback |

Secret wajib: `CD_APP_PRIVATE_KEY`. Output: tidak ada. Permission: `contents: read`.

Variable: `CD_APP_CLIENT_ID`, `CD_INFRA_OWNER`, `CD_INFRA_REPOSITORY`, `CD_BOT_LOGIN`, `CD_APPLICATION`, `CD_IMAGE_REPOSITORY`.
