# Panduan pemakaian

Cara memasang Platform Workflows pada repository aplikasi. Daftar input, secret, output, dan permission setiap workflow ada di [API.md](API.md).

Untuk agent: selesaikan dulu [Implementing CI/CD From This Repository](../README.md#implementing-cicd-from-this-repository). Jangan mengubah apa pun sebelum pemilik menyetujui rencana.

- [Memilih jalur](#memilih-jalur)
- [Setup caller](#setup-caller) ([urutan job standar](#urutan-job-standar))
- [Konfigurasi repository](#konfigurasi-repository)
- [Delivery policy dan flash release](#delivery-policy-dan-flash-release)
- [Jalur A: server Docker Compose](#jalur-a-server-siap) (A1–A11)
- [Operasi setelah onboarding](#operasi-setelah-onboarding)
- [Jalur B: PaaS](#jalur-b-paas)
- [CI tanpa deployment](#ci-tanpa-deployment) ([tanpa container](#tanpa-container))
- [Repository private tanpa attestation](#repository-private-tanpa-attestation)
- [Penyesuaian stack dan package manager](#penyesuaian-stack-dan-package-manager)
- [Pemecahan masalah](#pemecahan-masalah)

## Memilih jalur

| Situasi | Baca |
|---|---|
| Server Docker Compose yang shared runtime-nya sudah terpasang | [Jalur A](#jalur-a-server-siap) |
| Server baru, atau belum ada shared runtime | [Setup server](DEPLOYMENT.md), lalu Jalur A |
| PaaS seperti Vercel | [Jalur B](#jalur-b-paas) |
| CI tanpa deployment | [CI tanpa deployment](#ci-tanpa-deployment) |
| Aplikasi .NET atau Flutter | [.NET](#net), [Flutter](#flutter) |
| Repository private tanpa artifact attestation | [Repository private](#repository-private-tanpa-attestation) |
| Stack selain Go + React + SQLite, atau package manager selain npm | Juga [Penyesuaian stack](#penyesuaian-stack-dan-package-manager) |

Jalur server menempatkan staging dan production satu aplikasi di host yang sama. Yang didukung: Go, Node.js, Java (Maven), dan PHP (Composer), dengan SQLite, PostgreSQL (Flyway, goose, atau Drizzle), atau tanpa database. Selain itu perlu pekerjaan di platform dulu; mulai dari `ci-only`. Jalur server juga butuh akses ke repository private `platform-infra`.

## Setup caller

Salin template dari [`examples/phase16/`](../examples/phase16/README.md) ke `.github/workflows/` repository aplikasi, ganti `__PLATFORM_SHA__` di setiap baris `uses:`, lalu sesuaikan image name, versi bahasa, working directory, port, dan health path. Mulai dengan `policy: ci-only`, `records: false`, dan `force-full: true`.

Contoh minimal service Go (container di-publish hanya pada push ke `main`):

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

### Urutan job standar

Contoh caller CI memakai file `.github/workflows/ci.yaml` bernama `Continuous Integration` dengan urutan berikut:

| Job ID | Nama job | Memanggil |
|---|---|---|
| `plan` | `PR validation plan` | `pr-plan.yaml` |
| satu per bagian, mis. `backend` | `Backend`, `Frontend`, `App` | `ci-<language>.yaml` |
| `source-security` | `Source Security` | `source-security.yaml` |
| `container` | `Container` | `container-release.yaml` atau `container-build.yaml` |
| `test` | `Build and Test` | `ci-gate.yaml` |
| `delivery` | `Delivery` | `delivery.yaml` |

Hapus job yang tidak diperlukan. Flash release menambah job yang memanggil `image-scan.yaml`.

### Versi platform

Rilis diberi tag `vMAJOR.MINOR.PATCH`. Caller memakai commit SHA dari tag yang sudah direview, bukan nama tag atau `main`. Cari rilis stabil terbaru, jangan menyalin versi dari dokumentasi atau repository lain:

```sh
gh api repos/Rizz404/platform-workflows/tags --jq '[.[] | select(.name | contains("-") | not)][0] | .name + " " + .commit.sha'
```

## Konfigurasi repository

### Variable dan secret repository

| Nama | Jenis | Dipakai untuk |
|---|---|---|
| `DOCKERHUB_USERNAME` | Variable | Publish image |
| `DOCKERHUB_TOKEN` | Secret | Publish image (teruskan hanya pada push ke `main`) |
| `CD_APPLICATION` | Variable | Slug aplikasi yang terdaftar di host |
| `CD_IMAGE_REPOSITORY` | Variable | Image repository yang diharapkan |
| `CD_REQUIRED_JOBS` | Variable | JSON array nama job yang wajib sukses pada run rilis |
| `CD_RELEASE_WORKFLOW_ID` | Variable | ID numerik workflow CI milik caller |
| `CD_HOST`, `CD_PORT` | Variable | Host deployment dan port SSH |

### GitHub environments

| Environment | Secret | Variable |
|---|---|---|
| `staging`, `production` | `CD_SSH_KEY` (private key tanpa passphrase), `CD_KNOWN_HOSTS` | Override variable di atas bila perlu; opsional `CD_TS_CLIENT_ID`, `CD_TS_AUDIENCE`, `CD_TS_HOST` |
| `deployment-records` | `CD_APP_PRIVATE_KEY` | `CD_APP_CLIENT_ID`, `CD_INFRA_OWNER`, `CD_INFRA_REPOSITORY`, `CD_BOT_LOGIN` |

`deploy.yaml` memeriksa format SSH key dan memastikan `CD_KNOWN_HOSTS` memuat host tujuan sebelum terhubung. Host key checking selalu strict.

Bila `CD_TS_CLIENT_ID` diisi, runner bergabung ke tailnet sebagai `tag:ci` lewat Tailscale workload identity federation (OIDC, tanpa secret tersimpan) dan terhubung ke `CD_TS_HOST`. Host key tetap diverifikasi terhadap entri `CD_HOST`. Bila join gagal atau `CD_TS_HOST` tidak terjangkau, job memakai `CD_HOST` dengan warning. Jalur dipilih sebelum request dikirim. Kosongkan `CD_TS_CLIENT_ID` untuk selalu memakai alamat publik.

### Syarat caller

- File workflow CI harus `.github/workflows/ci.yaml`.
- Berikan permission sesuai [API.md](API.md); template di `examples/phase16/` sudah memuatnya.
- Pakai satu concurrency group (misalnya `platform-cd`) untuk CI, deployment, rollback, dan record agar operasi lifecycle berurutan.
- Pin semua pemanggilan reusable workflow ke satu commit SHA yang sama.

## Delivery policy dan flash release

| `policy` | Staging | Production |
|---|---|---|
| `ci-only` | Mati | Mati |
| `manual` | Otomatis saat push ke `main` | Promosi manual |
| `automatic` | Otomatis saat push ke `main` | Otomatis setelah staging sukses |

Dengan `records: true`, bukti staging dan production yang terverifikasi ditulis ke repository infrastruktur lewat `deployment-record.yaml`. Staging dan production selalu memakai image digest yang sama; promosi memakai rilis yang sedang aktif di staging.

### Flash release

Flash release menukar pemeriksaan dengan waktu: image scan, smoke test, dan staging dilewati, lalu rilis langsung ke production. Test, source scan, secret scan repository, provenance, serta backup dan health check di host tetap berjalan. Backup, health check, dan pengembalian image lama dikerjakan runtime di `platform-infra`. Production bisa down sampai pengembalian selesai.

Fitur ini mati secara default. Untuk repository dengan `policy: automatic`:

1. Set `direct_enabled: true` di konfigurasi production pada host (`platform-infra`).
2. Isi `flash-label: flash` pada `pr-plan.yaml` dan beri job-nya `pull-requests: read`.
3. Kirim `flash: ${{ needs.plan.outputs.flash == 'true' }}` ke `container-release.yaml` dan `delivery.yaml`.
4. Tambahkan job yang memanggil `image-scan.yaml` dengan digest hasil publish saat `flash` bernilai `true`. Image harus bisa dibaca publik.

Merge ke `main` menjadi flash release hanya bila pull request-nya berlabel tersebut. Jalur normal dipakai bila perubahan menyentuh file migration, schema, atau SQL; bila ada perubahan aplikasi sebelumnya yang belum sampai production; saat re-run; dengan `force-full: true`; atau bila ada yang tidak bisa dipastikan. Staging tetap di rilis lamanya sampai rilis normal berikutnya.

## Jalur A Server siap

Untuk aplikasi pada host yang shared runtime-nya sudah siap. Jika host belum siap, mulai dari [panduan setup server](DEPLOYMENT.md). Contoh memakai pola Go + React + SQLite; untuk stack lain, lihat [Penyesuaian stack](#penyesuaian-stack-dan-package-manager). Template aplikasi baru ini belum pernah dijalankan end-to-end, jadi verifikasi setiap langkah.

### Aturan membaca template

- **PLACEHOLDER**: semua token `__NAMA_NILAI__` harus diganti dengan nilai aktual sebelum command dijalankan atau file disimpan. Token yang sama harus memiliki arti yang sama pada semua file. Nilai yang berasal dari langkah sebelumnya (digest, workflow ID, public key) tidak boleh ditebak.
- **WAJIB / KONTRAK**: pertahankan sintaks, input/output reusable workflow, nama variable/secret platform, gate, path internal executor, dan nama environment `staging`, `production`, `deployment-records` selama menggunakan interface ini. `__PLATFORM_SHA__` adalah commit SHA rilis platform-workflows dari A1. `main` adalah branch yang diasumsikan verifier; jangan ganti tanpa review platform.
- **PILIHAN TEMPLATE**: contoh pola Go + Node + SQLite mengandung command dan nama env khusus stack. Itu bukan kewajiban universal. Ganti bagian build/test dan env dengan kontrak source sendiri; hapus job yang tidak relevan beserta seluruh referensinya.
- **OPSIONAL**: hanya tambahkan fitur bila relevan (misalnya internal metrics, dependency review, CI Compose untuk external DB/cache). Tidak perlu file kosong untuk menyeragamkan jumlah file.
- **DILARANG**: menjalankan placeholder mentah, commit secrets, mengurangi security gate agar lulus, mengubah evidence/backup secara manual, atau memakai tag mutable sebagai authority production.

Template bukan file siap pakai sebelum semua substitusi dan penyesuaian stack selesai. `__TOKEN__` adalah marker dokumentasi, bukan Bash variable, GitHub expression, atau Compose interpolation. Jangan mengubah `${{ ... }}`, `${APP_IMAGE:?...}`, `$RUN_ID` dan syntax asli lainnya menjadi marker. Ganti token secara manual/editor; nilai path dalam contoh shell diasumsikan tidak mengandung spasi atau shell metacharacters. Jika path aktual mengandung spasi, quote argumen dengan benar. Isi angka YAML (port, UID, CPU, PID) sebagai angka, bukan string; pertahankan string JSON/Compose yang memang harus quoted. Jangan mengganti token secara global pada source repository lain.

Sebelum setiap build, commit atau perubahan server, cari marker yang tertinggal hanya pada file konfigurasi yang sedang diedit. Contoh dari root app repo (setelah A2/A3 dibuat):

```bash
grep -nE '__[A-Z][A-Z0-9_]*__' Dockerfile .env.example docker-compose.yml compose.staging.yaml compose.production.yaml .github/workflows/ci.yaml .github/dependabot.yaml
```

Expected: tidak ada hasil (grep exit 1 berarti tidak ditemukan). Jangan menjalankan pencarian pada file `.env` asli, private key atau file yang berisi secret. Ulangi untuk file baru di langkah berikutnya. Ini pemeriksaan marker, bukan pengganti validasi schema atau test.

### A1 Prasyarat dan identitas project

**Lokasi:** root repository aplikasi sendiri. Command workstation menggunakan Bash (Linux, macOS atau WSL), bukan path komputer tertentu. Command server menggunakan Bash melalui SSH dengan hak root yang disetujui; gunakan `sudo` sesuai kebijakan host. GitHub CLI sudah login, Git dan Python 3 tersedia; Ansible hanya di control node. Gunakan shell lain dengan adaptasi sintaks.

Siapkan GitHub repository dengan main, registry Docker Hub, izin attestation yang dibutuhkan, server yang telah lulus [panduan setup server](DEPLOYMENT.md), domain production dan akses operator infra. Lindungi workflow, environment, credentials dan main. Contoh hanya untuk project/operator dalam satu trust boundary; jangan memberikan shared GitHub App key kepada tenant yang tidak dipercaya.

Isi lembar identitas berikut sebelum membuat file. Simpan nilai non-secret sebagai catatan kerja pribadi agar setiap langkah memakai nilai yang sama. Jangan commit catatan yang berisi credentials.

| Placeholder | Isi dan aturan |
|---|---|
| `__APP_SLUG__` | Slug aplikasi yang stabil, huruf kecil/angka/hyphen sesuai validasi infra; bukan nama display. |
| `__GITHUB_OWNER__`, `__GITHUB_REPO__` | Owner dan nama repository GitHub aktual. Tidak harus sama dengan slug. |
| `__REGISTRY_NAMESPACE__`, `__REGISTRY_USERNAME__`, `__IMAGE_NAME__` | Namespace, akun login registry dan nama image aktual; akun login tidak selalu sama dengan namespace. |
| `__BACKEND_DIR__`, `__FRONTEND_DIR__` | Path relatif terhadap root repo; gunakan `.` bila source ada di root. |
| `__GO_VERSION__`, `__NODE_VERSION__` | Versi toolchain sesuai source/lockfile dan CI. Untuk Go, pilih patch terbaru: `ci-go` menjalankan `govulncheck` dan gagal bila standard library versi tersebut memiliki kerentanan yang terjangkau. |
| `__NODE_PACKAGE_MANAGER__`, `__NODE_PACKAGE_MANAGER_VERSION__` | `npm`, `bun`, `pnpm` atau `yarn` (4 atau lebih baru) sesuai lockfile, dan versi exact `X.Y.Z` yang sama dengan lokal/provider. Untuk `npm`, hapus baris versi. Lihat [Package manager Node.js](#package-manager-nodejs). |
| `__CONTAINER_PORT__`, `__HEALTH_PATH__` | Port internal (angka) dan path endpoint health yang benar (diawali `/`). |
| `__CONTAINER_HEALTH_URL__`, `__LOCAL_HEALTH_URL__`, `__STAGING_HEALTH_URL__`, `__PRODUCTION_LOCAL_HEALTH_URL__`, `__PRODUCTION_PUBLIC_HEALTH_URL__` | URL health lengkap: untuk internal/local/staging/production lokal gunakan `http://127.0.0.1:` + port yang sesuai + health path; public gunakan `https://` + domain + health path. |
| `__APP_SERVICE__`, `__DATA_VOLUME__` | Nama service aplikasi dan named volume di Compose. |
| `__RUNTIME_DIR__`, `__STATIC_DIR__`, `__DATA_DIR__` | Path absolut di dalam container; static/data path harus mengikuti kontrak aplikasi. |
| `__SQLITE_FILENAME__` | Nama file SQLite relatif terhadap data mount, misalnya `db.sqlite` hanya jika source memakai nama itu. |
| `__RUNTIME_ID__` | UID/GID non-root numerik stabil pada contoh ini; bila berbeda, ubah Dockerfile dan Compose bersama. |
| `__LOCAL_PORT__`, `__STAGING_PORT__`, `__PRODUCTION_PORT__` | Port host yang kosong; staging dan production berbeda, tidak sama dengan port internal secara otomatis. |
| `__STAGING_PROJECT__`, `__PRODUCTION_PROJECT__` | Compose project names unik dan stabil untuk isolasi resources. |
| `__STAGING_DIR__`, `__PRODUCTION_DIR__` | Direktori absolut server yang disetujui operator, terpisah dan trusted; bukan path clone workstation. |
| `__CD_HOST__`, `__SSH_PORT__`, `__PRODUCTION_DOMAIN__` | Alamat SSH, port SSH dan domain production aktual (domain tanpa skema). |
| `__INFRA_OWNER__`, `__INFRA_REPO__`, `__HOST_ALIAS__` | Owner/nama repo infra dan alias host inventory aktual. |
| `__INVENTORY_FILE__`, `__REGISTRATION_FILE__` | Path relatif inventory dan manifest registration di repo infra. |
| `__APP_CLIENT_ID__`, `__BOT_SLUG__` | Client ID GitHub App records dan slug bot (tanpa suffix `[bot]`). |

Nama registry, GitHub repo, Compose project, service, dan slug adalah identitas berbeda. Samakan hanya jika sengaja dipilih. Gunakan nilai yang sama setiap kali token yang sama muncul. Jangan ubah `Rizz404/platform-workflows` atau pin jika memakai library asli.

```bash
git switch main
git pull --ff-only
git switch -c chore/adopt-shared-ci
gh api repos/Rizz404/platform-workflows/tags --jq '[.[] | select(.name | contains("-") | not)][0] | .name + " " + .commit.sha'
```

Hasilnya tag stabil terbaru dan commit SHA-nya. Pakai SHA itu sebagai `__PLATFORM_SHA__` di semua caller. Jangan mencampur pin dari versi berbeda.

### A2 Siapkan file aplikasi

Bagian ini mengajarkan struktur file, bukan mewajibkan nama direktori atau stack. Satu pola yang dipakai sampai production adalah build frontend Node/npm, build backend Go, runtime Alpine dengan SQLite. Source dan tests harus sudah ada. Jika berbeda, pilih bagian yang relevan dari [Penyesuaian stack](#penyesuaian-stack). Untuk PostgreSQL/Redis, tambahkan disposable Compose smoke dan database adapter yang sesuai; jangan memakai kontrak SQLite.

#### A2.1 Mendapatkan digest base image

Tag seperti `24-alpine`, `1.27-alpine`, atau `latest` adalah label yang dapat menunjuk image berbeda pada waktu berbeda. Digest `sha256:` diikuti 64 karakter hex mengidentifikasi manifest atau index tertentu secara immutable. Format `registry/namespace/image:tag@sha256:digest` mempertahankan tag yang mudah dibaca, tetapi pemilihan image dilakukan berdasarkan digest. Digest tidak menjamin image aman; tetap scan dan perbarui melalui PR.

**Langkah 1:** pilih image resmi dan tag versi yang cocok dengan toolchain, OS, arsitektur runner/target dan dependency aplikasi. Ulangi langkah berikut untuk setiap `FROM` (frontend builder, backend builder dan runtime), termasuk image dependency di Compose yang harus dipin. `__BASE_IMAGE__` adalah nama fully qualified (misalnya pola `docker.io/library/node`); `__BASE_TAG__` adalah tag versi aktual.

**Docker dengan Buildx (inspeksi registry, tidak perlu pull semua layer):**

```bash
docker buildx imagetools inspect __BASE_IMAGE__:__BASE_TAG__
```

Perhatikan `Digest:` pada bagian paling atas. Jika hasilnya manifest list/OCI index, itulah digest lintas arsitektur; bagian `Manifests` menunjukkan digest child masing-masing platform. Pilih index yang mencakup semua platform target jika butuh build lintas arsitektur. Jika sengaja hanya mendukung satu platform, pilih child manifest platform itu dan dokumentasikan batasannya. Jangan menyalin digest attestation, config atau layer.

**Podman (cek image yang dipull):**

```bash
podman pull __BASE_IMAGE__:__BASE_TAG__
podman image inspect __BASE_IMAGE__:__BASE_TAG__ --format '{{json .RepoDigests}}'
podman image inspect __BASE_IMAGE__:__BASE_TAG__ --format '{{.Os}}/{{.Architecture}} {{.Digest}}'
```

Ambil referensi repository yang benar dari `RepoDigests`. Digest lokal dapat berupa manifest platform yang dipull, bukan index registry. Jangan menganggap hasil Podman lokal otomatis multi-arch. Untuk mendapatkan top-level registry digest tanpa Docker daemon, gunakan Skopeo (tool terpisah; instal melalui package manager tepercaya jika belum ada):

```bash
skopeo inspect --format '{{.Digest}}' docker://__BASE_IMAGE__:__BASE_TAG__
skopeo inspect --raw docker://__BASE_IMAGE__:__BASE_TAG__
```

Jika output adalah index, periksa daftar platform pada `manifests`. Periksa ulang pinned reference dengan registry inspection/pull pada engine dan arsitektur target. Jangan menggunakan Image ID dari `docker images`/`podman images`, SHA commit Git, digest layer, atau hash file Dockerfile. Ketika tag berubah setelah digest dicatat, gunakan digest yang telah diverifikasi; jangan diam-diam mengganti digest untuk mengejar tag baru.

**Langkah 2:** gunakan hanya bagian hex 64 karakter untuk token `__FRONTEND_BASE_DIGEST_HEX__`, `__BACKEND_BASE_DIGEST_HEX__`, `__RUNTIME_BASE_DIGEST_HEX__` karena prefix `sha256:` sudah ada pada template. Untuk setiap stage, isi nama image dan tag terkait di Dockerfile (misalnya `__FRONTEND_BASE_IMAGE__` dan `__FRONTEND_BASE_TAG__` untuk frontend), serta digest dari image yang sama. Jangan menyalin digest antarimage.

```dockerfile
FROM __BASE_IMAGE__:__BASE_TAG__@sha256:__BASE_DIGEST_HEX__ AS build
```

Itu hanya bentuk referensi, bukan Dockerfile lengkap. Verifikasi pull exact reference dengan `podman pull __BASE_IMAGE__:__BASE_TAG__@sha256:__BASE_DIGEST_HEX__` atau command `docker pull` yang setara. Setelah pinned, build dan scan; gunakan Dependabot untuk mengusulkan pembaruan digest, bukan melepas pin atau memakai `latest`. Digest dari image aplikasi hasil build CI berbeda dari base digest: release metadata menyediakan image digest deployment otomatis di A4. SHA pin reusable workflow adalah Git commit 40 hex, bukan OCI digest.

`container-build.yaml` hanya membangun `linux/amd64`, jadi image aplikasi dari workflow ini tidak multi-arch walaupun base image-nya index lintas arsitektur.

Referensi resmi: [Docker Buildx imagetools inspect](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/), [Podman image inspect](https://docs.podman.io/en/latest/markdown/podman-image-inspect.1.html), [Skopeo inspect](https://github.com/containers/skopeo/blob/main/docs/skopeo-inspect.1.md).

#### A2.2 Dockerfile dan konfigurasi build

**File: `Dockerfile` (root repo).** Referensi opsional: [Dockerfile LRC Translate](https://github.com/Rizz404/lrc-translate/blob/676fbc119cb4f9e685c63372f97ee48eb51eb25d/Dockerfile). Struktur multi-stage untuk pola Go + npm di atas. Token dalam `FROM`, path build, output, nama user, env dan health harus diisi. Command `npm ci`, `npm run build`, `go mod download` dan `go build` adalah pilihan khusus stack ini, bukan aturan universal. Ganti seluruh stage jika stack berbeda. Template mengasumsikan pure-Go SQLite driver (`CGO_ENABLED=0`), frontend build statis dan runtime Alpine yang memiliki `wget`; jika tidak cocok, gunakan build/runtime/health command yang benar.

```dockerfile
FROM __FRONTEND_BASE_IMAGE__:__FRONTEND_BASE_TAG__@sha256:__FRONTEND_BASE_DIGEST_HEX__ AS frontend-build
WORKDIR __FRONTEND_BUILD_DIR__
COPY __FRONTEND_DIR__/package.json __FRONTEND_DIR__/package-lock.json ./
RUN npm ci
COPY __FRONTEND_DIR__/ ./
RUN npm run build

FROM __BACKEND_BASE_IMAGE__:__BACKEND_BASE_TAG__@sha256:__BACKEND_BASE_DIGEST_HEX__ AS backend-build
WORKDIR __BACKEND_BUILD_DIR__
COPY __BACKEND_DIR__/go.mod __BACKEND_DIR__/go.sum ./
RUN go mod download && go mod verify
COPY __BACKEND_DIR__/ ./
RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -o __BUILD_BINARY_PATH__ __GO_ENTRY_PACKAGE__

FROM __RUNTIME_BASE_IMAGE__:__RUNTIME_BASE_TAG__@sha256:__RUNTIME_BASE_DIGEST_HEX__
RUN apk add --no-cache ca-certificates tzdata && addgroup -S -g __RUNTIME_ID__ __RUNTIME_USER__ && adduser -S -D -H -u __RUNTIME_ID__ -G __RUNTIME_USER__ __RUNTIME_USER__
WORKDIR __RUNTIME_DIR__
COPY --from=backend-build __BUILD_BINARY_PATH__ __RUNTIME_DIR__/__BINARY_NAME__
COPY --from=frontend-build __FRONTEND_BUILD_DIR__/__FRONTEND_OUTPUT_DIR__ __STATIC_DIR__
# After the app files, so application changes also refresh a stale cached upgrade.
RUN apk upgrade --no-cache
ENV PORT=__CONTAINER_PORT__ STATIC_DIR=__STATIC_DIR__ DB_DRIVER=sqlite DB_DSN=__DATA_DIR__/__SQLITE_FILENAME__
RUN mkdir -p __DATA_DIR__ && chown -R __RUNTIME_USER__:__RUNTIME_USER__ __DATA_DIR__
USER __RUNTIME_ID__:__RUNTIME_ID__
EXPOSE __CONTAINER_PORT__
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD wget -q -T 3 -O /dev/null __CONTAINER_HEALTH_URL__ || exit 1
ENTRYPOINT ["__RUNTIME_DIR__/__BINARY_NAME__"]
```

| Bagian | Kontrak dan pilihan |
|---|---|
| Base image | **Wajib** pilih image tepercaya, tag versi + digest valid per stage. Runtime Alpine diperlukan hanya untuk command `apk`/`adduser` di template ini. |
| Build path | `__FRONTEND_BUILD_DIR__`, `__BACKEND_BUILD_DIR__`, `__BUILD_BINARY_PATH__` adalah path absolut di build container. `__GO_ENTRY_PACKAGE__` relatif terhadap Go module (misalnya `./cmd/server`), `__FRONTEND_OUTPUT_DIR__` relatif terhadap frontend build dir (misalnya `dist`). `__BINARY_NAME__` nama file executable, bukan path. |
| Dependency | **Wajib** lockfile/versi reproducible, COPY manifest yang benar. npm/Go command boleh diganti sesuai stack. Jangan copy secrets ke image layer. |
| Runtime | **Wajib** user non-root stabil (`__RUNTIME_USER__` adalah nama user/group), executable dapat dijalankan, data mount writable oleh user tersebut. `__RUNTIME_DIR__` harus cocok dengan entrypoint. Jangan chmod/chown volume existing secara membabi buta. |
| Environment | `PORT`, `STATIC_DIR`, `DB_DRIVER`, `DB_DSN` adalah nama env contoh aplikasi, bukan input platform. Ganti atau hapus jika source tidak membacanya; konsisten dengan `.env.example` dan env runtime. |
| Health | **Wajib** healthcheck yang benar dan bisa dijalankan di runtime. Port/path harus sama dengan CI dan smoke. Interval/timeout/retries angka contoh yang boleh disesuaikan dengan startup time. |

**File: `.dockerignore`** (gabungkan dengan existing; pola npm/SQLite berikut relevan hanya untuk stack contoh).

```text
.git
.github
**/node_modules
**/dist
**/.env
**/.env.*
!**/.env.example
**/*.sqlite
**/*.sqlite-wal
**/*.sqlite-shm
**/*.pem
**/*.key
```

Wajib mengecualikan secret, data runtime, backup dan output/cache yang tidak diperlukan. Sesuaikan pola ekstensi/nama DB dan build output dengan aplikasi; jangan mengecualikan file yang diperlukan build. `.dockerignore` bukan pengganti `.gitignore`.

#### A2.3 Compose dan environment

**File: `.env.example`** (nama env hanya contoh kontrak source, nilai non-secret).

```dotenv
PORT=__CONTAINER_PORT__
STATIC_DIR=__STATIC_DIR__
DB_DRIVER=sqlite
DB_DSN=__DATA_DIR__/__SQLITE_FILENAME__
```

Tambahkan env aplikasi sendiri dan dummy value untuk secrets yang harus diisi. Jangan commit `.env` asli. Pastikan `.gitignore` mengabaikan `.env`, private keys, data runtime dan backup, tetapi mempertahankan `.env.example`.

**File: `docker-compose.yml`** untuk build lokal/standalone (nama file konvensi panduan). Bukan authority production.

```yaml
services:
  __APP_SERVICE__:
    build: .
    env_file: [.env]
    ports:
      - "127.0.0.1:__LOCAL_PORT__:__CONTAINER_PORT__"
    volumes:
      - __DATA_VOLUME__:__DATA_DIR__
volumes:
  __DATA_VOLUME__: {}
```

**File: `compose.staging.yaml` dan `compose.production.yaml`**. Gunakan pola yang sama; buat dua file, gunakan konfigurasi terpisah bila resource/monitoring berbeda. Nama file ini konvensi, sedangkan target JSON `compose_files` wajib menunjuk file yang benar.

```yaml
services:
  __APP_SERVICE__:
    image: "${APP_IMAGE:?APP_IMAGE is required}"
    restart: unless-stopped
    user: "__RUNTIME_ID__:__RUNTIME_ID__"
    env_file: [.env]
    ports:
      - "127.0.0.1:${APP_PORT:?APP_PORT is required}:__CONTAINER_PORT__"
    volumes:
      - __DATA_VOLUME__:__DATA_DIR__
    mem_limit: __MEMORY_LIMIT__
    cpus: __CPU_LIMIT__
    pids_limit: __PIDS_LIMIT__
    security_opt:
      - no-new-privileges:true
volumes:
  __DATA_VOLUME__: {}
```

| Bagian | Kontrak dan pilihan |
|---|---|
| Service | `__APP_SERVICE__` bebas dipilih, **wajib sama** dengan target JSON `service`. `__DATA_VOLUME__` bebas dipilih; SQLite mount destination harus sama dengan `__DATA_DIR__`. |
| Image | **Wajib** staging/production memakai prebuilt immutable release. `APP_IMAGE` adalah variable yang digunakan template; executor mengelola override `compose.release.yaml`. Jangan ubah variable ini menjadi fallback tag `latest`, jangan build source di server. |
| Port | Loopback binding sesuai pola reverse proxy. `APP_PORT` dipakai template untuk host port; isi staging/production berbeda melalui `.env`. Internal port harus cocok dengan source, health dan CI. |
| Runtime | **Wajib** non-root, non-privileged, ownership benar, limits sesuai kapasitas. `__MEMORY_LIMIT__` misalnya `512m`, `__CPU_LIMIT__` angka CPU, `__PIDS_LIMIT__` integer positif. Restart policy dan batas resource adalah pilihan yang harus diuji. |
| Isolation | **Wajib** project/env/volume/DB terpisah; jangan gunakan shared external DB atau volume lintas env tanpa adapter yang telah divalidasi. Named volume biasa terisolasi oleh Compose project. |
| Dependencies | Opsional bila app perlu DB/cache/service lain; sesuaikan health/dependency services dan backup adapter. Untuk CI external DB/cache, gunakan disposable [compose.ci-smoke.yaml](https://github.com/Rizz404/portfolio-api/blob/a6335d031448707fcf7a2eec6778206cdb35eee2/compose.ci-smoke.yaml) sebagai referensi. Jangan gunakan DB production. |
| Monitoring | Opsional internal metrics network/alias; provision dahulu, jangan expose metrics publik tanpa kontrol. HTTPS health production tetap diuji. |

#### A2.4 Validasi lokal

Buat `.env` dari `.env.example` bila belum ada, isi nilai aktual lokal. Pastikan `__LOCAL_PORT__` kosong, `__LAB_CONTAINER__` dan `__LAB_VOLUME__` adalah nama lab unik yang belum ada, dan seluruh token sudah diganti. Gunakan Docker atau Podman sesuai lingkungan; di bawah menggunakan Podman. Tag `ci` hanya untuk image lokal, bukan release production.

```bash
podman build -t localhost/__IMAGE_NAME__:ci .
podman run -d --name __LAB_CONTAINER__ --env-file .env -p 127.0.0.1:__LOCAL_PORT__:__CONTAINER_PORT__ -v __LAB_VOLUME__:__DATA_DIR__ localhost/__IMAGE_NAME__:ci
curl -fsS __LOCAL_HEALTH_URL__
podman inspect __LAB_CONTAINER__ --format '{{.State.Health.Status}}'
```

Tunggu startup sehat sebelum curl/inspect. Periksa DB dibuat dan business smoke aman; validasi persistence dan UID/GID juga pada Docker target. Bersihkan hanya container/volume lab yang dibuat khusus (volume dihapus hanya jika data disposable). Jangan global prune. Jalankan Go dan npm tests sesuai source.

### A3 Implementasi CI

**File: `.github/workflows/ci.yaml`**. Mulai dengan `policy: ci-only`, `records: false`, dan `force-full: true`. Ini satu caller lengkap untuk contoh utama; nantinya hanya policy dan mappings yang ditambahkan. Ganti registry namespace, image name, versi Go/Node, working directories, port dan health path menggunakan lembar A1. `context: .` dan `dockerfile: Dockerfile` mengikuti layout root template; sesuaikan jika berbeda. Job IDs, `needs`, output/secret mapping, permission, concurrency dan fail-closed gate adalah kontrak caller; jangan ubah sembarangan. `policy: ci-only` mencegah deployment awal. Untuk stack lain gunakan [Penyesuaian stack](#penyesuaian-stack), bukan menyalin kedua reference apps sekaligus. Nama job yang dipertahankan akan dipakai saat mendaftarkan verifier di A8.

Salin [go-node-ci.yaml](../examples/phase16/go-node-ci.yaml), atau [java-ci.yaml](../examples/phase16/java-ci.yaml) untuk Java, atau [php-ci.yaml](../examples/phase16/php-ci.yaml) untuk PHP. Pada semua baris `uses:`, ganti `__PLATFORM_SHA__` dengan SHA dari A1. Untuk package manager selain npm, tambahkan `package-manager` dan `package-manager-version` pada `ci-node.yaml`. Untuk CI yang butuh DB atau cache, tambahkan `smoke-compose-file` pada job `container`.

**File: `.github/dependabot.yaml`**. Contoh cadence weekly dari baseline, bukan kebijakan keamanan final. Gunakan ecosystem yang benar; `__BACKEND_DEPENDABOT_DIR__` dan `__FRONTEND_DEPENDABOT_DIR__` adalah path dari root repo dengan leading slash, misalnya `/` bila package manifest ada di root. `weekly` adalah pilihan jadwal yang harus direview, bukan kewajiban. Docker base digest tetap pinned. Update lewat reviewed PR.

```yaml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: weekly
  - package-ecosystem: gomod
    directory: __BACKEND_DEPENDABOT_DIR__
    schedule:
      interval: weekly
  - package-ecosystem: npm
    directory: __FRONTEND_DEPENDABOT_DIR__
    schedule:
      interval: weekly
  - package-ecosystem: docker
    directory: /
    schedule:
      interval: weekly
```

**GitHub settings:** set Docker Hub variables dan token dengan izin publish minimum. Token jangan di-echo atau commit.

```bash
gh variable set DOCKERHUB_USERNAME --body __REGISTRY_USERNAME__
gh secret set DOCKERHUB_TOKEN
```

Conditional secret di caller bukan batas keamanan untuk contributor yang bisa mengubah workflow di branch repo yang sama. Untuk contributor tidak dipercaya, isolasi publish credential ke main-only environment pada publish job melalui reviewed shared-workflow change; jangan lanjut production sebelum boundary tersebut siap. Fork PR tidak menerima secret repository biasa; jangan gunakan `pull_request_target` untuk untrusted code dengan secret.

### A4 PR pertama dan image release

Stage file yang dibuat. Jika `.gitignore` diubah, tambahkan dengan `git add .gitignore` sebelum commit. Jangan stage `.env`.

```bash
git add .github/workflows/ci.yaml .github/dependabot.yaml Dockerfile .dockerignore .env.example docker-compose.yml compose.staging.yaml compose.production.yaml
git commit -m "ci(platform): adopt shared validation and release workflows"
git push -u origin HEAD
gh pr create --base main --fill
gh pr checks --watch --interval 10
```

Atur ruleset main: require PR, strict up-to-date checks, no bypass; pilih nama aggregate dan independent checks dari PR aktual. Jangan require container check yang dapat absent saat fast path. Sebelum merge pertama, pastikan existing external production trigger sudah di-hold atau tidak ada.

```bash
gh pr merge --squash --delete-branch
git switch main
git pull --ff-only
REVISION=$(git rev-parse HEAD)
RUN_ID=$(gh run list --workflow ci.yaml --branch main --commit "$REVISION" --event push --limit 1 --json databaseId --jq '.[0].databaseId')
gh run watch "$RUN_ID" --exit-status --interval 10
```

Jika run ID kosong, ulangi list setelah run terdaftar. Expected: PR lulus tanpa publish/deploy; main full CI, scan, SBOM, image publish, attestation, release metadata, policy CI-only. Jika run gagal, perbaiki penyebab sebelum lanjut. Pastikan frontend tests benar-benar berjalan, bukan skipped.

**Ambil baseline release sekali untuk bootstrap operator:** `__RELEASE_DIGEST_HEX__` berasal dari field `image` metadata release (ambil 64 hex setelah `@sha256:`), bukan base image dari A2.1. `__RELEASE_SOURCE_SHA__` berasal dari field `source_sha`. `RUN_ID`, `ATTEMPT`, `IMAGE`, `SOURCE_SHA` adalah Bash variable yang diisi command berikut, bukan marker. Pertahankan evidence dan exact release identity.

```bash
ATTEMPT=$(gh run view "$RUN_ID" --json attempt --jq '.attempt')
mkdir -p "$(git rev-parse --show-toplevel)/.git/onboarding/$RUN_ID-$ATTEMPT"
gh run download "$RUN_ID" --name "release-metadata-$RUN_ID-$ATTEMPT" --dir ".git/onboarding/$RUN_ID-$ATTEMPT"
META=".git/onboarding/$RUN_ID-$ATTEMPT/release-metadata.json"
IMAGE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["image"])' "$META")
SOURCE_SHA=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_sha"])' "$META")
gh attestation verify "oci://$IMAGE" --repo __GITHUB_OWNER__/__GITHUB_REPO__ --signer-workflow Rizz404/platform-workflows/.github/workflows/container-release.yaml --signer-digest __PLATFORM_SHA__ --source-ref refs/heads/main --source-digest "$SOURCE_SHA" --deny-self-hosted-runners
```

Periksa metadata repository, exact main SHA, run ID/attempt, signer dan digest dari run sukses. Gunakan exact verified digest untuk bootstrap, bukan `latest`. Ini pekerjaan awal operator, bukan input manual setiap deploy berikutnya. Jika registry private, auth pull/read dengan credential minimal. Jika artifact attestations tidak tersedia, jangan mengaktifkan verified CD ini; gunakan build-only/CI-only sampai prasyarat terpenuhi, atau untuk repository private baca [jalur tanpa attestation](#repository-private-tanpa-attestation).

### A5 Registrasi infrastructure

**Lokasi:** root clone infra milik operator, berbasis [platform-infra](https://github.com/Rizz404/platform-infra). Repo private tidak otomatis tersedia untuk pengguna umum. Gunakan source/runtime/guard yang compatible. Inventory dan registration harus menunjuk host yang benar. Jika host belum siap, buka [panduan setup server](DEPLOYMENT.md).

```bash
git switch main
git pull --ff-only
git switch -c feat/onboard-__APP_SLUG__
```

Tambahkan `__APP_SLUG__` ke manifest registration host yang sudah ada (path relatif infra). `__REGISTRATION_FILE__` harus menunjuk manifest registration host aktual, bukan nama file wajib installer. Jika host sudah melayani aplikasi lain, pertahankan semua entri existing; installer menulis ulang sudoers scope untuk seluruh daftar. Pada dedicated host baru yang hanya menjalankan contoh:

```yaml
cd_applications:
  - __APP_SLUG__
```

Gunakan inventory satu host yang telah diregistrasikan mengikuti panduan setup server. Isi `__INVENTORY_FILE__` dan `__HOST_ALIAS__` dari inventory yang benar. Sesuaikan nama aktual dan validation repo, jangan melewati validation bila konvensi baru belum didukung.

```bash
ansible-playbook -i __INVENTORY_FILE__ playbooks/install-cd.yaml --syntax-check
git add __REGISTRATION_FILE__
git commit -m "feat(infra): register __APP_SLUG__ delivery targets"
git push -u origin HEAD
gh pr create --base main --fill
gh pr checks --watch --interval 10
```

Setelah required checks lulus, merge dan install dari main yang direview, pada maintenance window tanpa transaksi aktif.

```bash
gh pr merge --squash --delete-branch
git switch main
git pull --ff-only
ansible-playbook -i __INVENTORY_FILE__ playbooks/install-cd.yaml --limit __HOST_ALIAS__ --list-hosts
ansible-playbook -i __INVENTORY_FILE__ playbooks/install-cd.yaml --limit __HOST_ALIAS__ -e cd_install_confirm=true -e @__REGISTRATION_FILE__ -K
```

Expected satu host, no failed tasks, sudoers valid; grants exact app/env dan grants existing tetap ada. Installer tidak otomatis membuat Compose, env, DB, target JSON, keys atau aplikasi running.

### A6 Bootstrap staging dan production

**Lokasi:** server target via SSH / Bash / root. Isi `__STAGING_DIR__`, `__PRODUCTION_DIR__`, Compose project dan port dari A1; direktori config/state/backup runtime tetap. Langkah ini khusus greenfield: untuk aplikasi yang sudah running, inventarisasi existing contract dan preserve DB/volume/network/port/UID. Jangan menimpa konfigurasi existing atau membuat ulang volume. Lakukan migration/maintenance review terpisah.

```bash
install -d -o root -g root -m 0700 __STAGING_DIR__ __PRODUCTION_DIR__ /var/backups/__APP_SLUG__ /opt/platform-cd/config/__APP_SLUG__
ss -lntup
```

Pastikan parent paths root-owned, tidak symlink atau writable oleh group/other. Port `__STAGING_PORT__` (staging) dan `__PRODUCTION_PORT__` (production) tidak boleh bentrok. Transfer dua Compose file yang telah direview dari app repo ke masing-masing directory server melalui operator (SCP/SFTP/Ansible), tanpa `.env` pribadi. Gunakan nama `compose.staging.yaml` dan `compose.production.yaml` pada template; bila berbeda, sesuaikan seluruh command dan target JSON. Owner root:root mode 0600. Buat `.env` root:root mode 0600 pada setiap directory. Jangan echo secrets.

Isi staging `.env` dengan nilai aktual. `APP_IMAGE` dan `APP_PORT` adalah input Compose pada template; `PORT`, `STATIC_DIR`, `DB_DRIVER`, `DB_DSN` adalah env contoh aplikasi yang harus mengikuti source. Secret asli hanya di target.

```dotenv
APP_IMAGE=docker.io/__REGISTRY_NAMESPACE__/__IMAGE_NAME__@sha256:__RELEASE_DIGEST_HEX__
APP_PORT=__STAGING_PORT__
PORT=__CONTAINER_PORT__
STATIC_DIR=__STATIC_DIR__
DB_DRIVER=sqlite
DB_DSN=__DATA_DIR__/__SQLITE_FILENAME__
```

Production gunakan verified baseline yang sama, `APP_PORT=__PRODUCTION_PORT__`, dan secrets/config production sendiri. Ganti digest placeholder dengan nilai dari A4. DB volume terpisah karena project names berbeda. Pastikan app nonroot dapat menulis named volume; uji initialization/permissions di lab, jangan chmod/chown recursively database existing. Registry private memerlukan pull-only credential server.

```bash
chown root:root __STAGING_DIR__/compose.staging.yaml __STAGING_DIR__/.env __PRODUCTION_DIR__/compose.production.yaml __PRODUCTION_DIR__/.env
chmod 600 __STAGING_DIR__/compose.staging.yaml __STAGING_DIR__/.env __PRODUCTION_DIR__/compose.production.yaml __PRODUCTION_DIR__/.env
docker compose -p __STAGING_PROJECT__ --project-directory __STAGING_DIR__ --env-file __STAGING_DIR__/.env -f __STAGING_DIR__/compose.staging.yaml config --quiet
docker compose -p __STAGING_PROJECT__ --project-directory __STAGING_DIR__ --env-file __STAGING_DIR__/.env -f __STAGING_DIR__/compose.staging.yaml pull
docker compose -p __STAGING_PROJECT__ --project-directory __STAGING_DIR__ --env-file __STAGING_DIR__/.env -f __STAGING_DIR__/compose.staging.yaml up -d --no-build --pull never --wait --wait-timeout 90
curl -fsS __STAGING_HEALTH_URL__
```

Setelah staging sehat, lakukan initial production baseline dengan izin operator:

```bash
docker compose -p __PRODUCTION_PROJECT__ --project-directory __PRODUCTION_DIR__ --env-file __PRODUCTION_DIR__/.env -f __PRODUCTION_DIR__/compose.production.yaml config --quiet
docker compose -p __PRODUCTION_PROJECT__ --project-directory __PRODUCTION_DIR__ --env-file __PRODUCTION_DIR__/.env -f __PRODUCTION_DIR__/compose.production.yaml pull
docker compose -p __PRODUCTION_PROJECT__ --project-directory __PRODUCTION_DIR__ --env-file __PRODUCTION_DIR__/.env -f __PRODUCTION_DIR__/compose.production.yaml up -d --no-build --pull never --wait --wait-timeout 90
curl -fsS __PRODUCTION_LOCAL_HEALTH_URL__
```

Expected dua isolated healthy runtime, exact verified digest, DB siap dibackup. Ambil baseline DB backup dan uji restore di lab sebelum CD. Atur DNS, reverse proxy, TLS dan business smoke menggunakan panduan setup server; staging jangan diekspos publik tanpa authorization. Jangan membuat `active.json` atau `previous.json` sendiri. First shared transaction akan menghasilkan active evidence pertama. Baseline production ini belum membuktikan automatic delivery.

### A7 Trusted config dan SSH keys

**Kontrak target JSON:** key `application`, `environment`, `repository`, `image_repository`, `directory`, `project`, `service`, `compose_files`, `env_file`, `database`, `dependency_services`, `smoke_urls`, `promotion_enabled` mengikuti interface executor. Untuk SQLite, `sqlite_mount_destination` dan `sqlite_filename` mengikuti mount/file aktual; jangan mengganti nama key atau mencampur adapter. `promotion_enabled` wajib false sampai pilot siap. `stop_after_promotion` opsional dan hanya untuk `staging.json`: `true` membuat staging mati di luar proses deploy. Gunakan path absolut tepercaya; `/opt/platform-cd/config`, `/var/lib/platform-cd`, `/var/backups/__APP_SLUG__` adalah layout runtime baseline, bukan direktori pilihan developer. Pertahankan `staging`/`production` dan isi semua token sesuai A1/A6. Tidak ada secret di JSON ini.

**File server:** `/opt/platform-cd/config/__APP_SLUG__/staging.json`

```json
{
  "application": "__APP_SLUG__",
  "environment": "staging",
  "repository": "__GITHUB_OWNER__/__GITHUB_REPO__",
  "image_repository": "docker.io/__REGISTRY_NAMESPACE__/__IMAGE_NAME__",
  "directory": "__STAGING_DIR__",
  "project": "__STAGING_PROJECT__",
  "service": "__APP_SERVICE__",
  "compose_files": [
    "__STAGING_DIR__/compose.staging.yaml"
  ],
  "env_file": "__STAGING_DIR__/.env",
  "database": "sqlite",
  "sqlite_mount_destination": "__DATA_DIR__",
  "sqlite_filename": "__SQLITE_FILENAME__",
  "dependency_services": [],
  "smoke_urls": [
    "__STAGING_HEALTH_URL__"
  ],
  "promotion_enabled": false,
  "stop_after_promotion": true
}
```

**File server:** `/opt/platform-cd/config/__APP_SLUG__/production.json` (public smoke URL contoh; tambahkan URL HTTPS aktual setelah DNS/TLS ready).

```json
{
  "application": "__APP_SLUG__",
  "environment": "production",
  "repository": "__GITHUB_OWNER__/__GITHUB_REPO__",
  "image_repository": "docker.io/__REGISTRY_NAMESPACE__/__IMAGE_NAME__",
  "directory": "__PRODUCTION_DIR__",
  "project": "__PRODUCTION_PROJECT__",
  "service": "__APP_SERVICE__",
  "compose_files": [
    "__PRODUCTION_DIR__/compose.production.yaml"
  ],
  "env_file": "__PRODUCTION_DIR__/.env",
  "database": "sqlite",
  "sqlite_mount_destination": "__DATA_DIR__",
  "sqlite_filename": "__SQLITE_FILENAME__",
  "dependency_services": [],
  "smoke_urls": [
    "__PRODUCTION_LOCAL_HEALTH_URL__"
  ],
  "promotion_enabled": false
}
```

```bash
chown root:root /opt/platform-cd/config/__APP_SLUG__/staging.json /opt/platform-cd/config/__APP_SLUG__/production.json
chmod 600 /opt/platform-cd/config/__APP_SLUG__/staging.json /opt/platform-cd/config/__APP_SLUG__/production.json
python3 -m json.tool /opt/platform-cd/config/__APP_SLUG__/staging.json > /dev/null
python3 -m json.tool /opt/platform-cd/config/__APP_SLUG__/production.json > /dev/null
```

Preflight read-only dari server (jika live runtime interface berbeda, audit dahulu):

```python
# Run with python3 as root on target host.
import sys
from pathlib import Path
sys.path.insert(0, '/opt/platform-cd/bin')
import transaction as tx
from entry import load, trusted
for env in ('staging', 'production'):
    path = Path('/opt/platform-cd/config/__APP_SLUG__') / (env + '.json')
    trusted(path)
    c = load(path)
    for f in [c['directory'], c['env_file'], *c['compose_files']]:
        trusted(f)
    tx.health(c)
    print(env, tx.identity(c), tx.schema(c), tx.runtime_contract(c), tx.dependencies(c))
```

Cocokkan identity dengan baseline terverifikasi, storage/schema dan runtime contract. Tidak menulis state. Jangan menambahkan approved schema pair untuk bypass migration.

**Workstation operator / Bash:** buat dua key scoped; jangan overwrite key existing. `__KEY_DIR__` adalah direktori absolut lokal pilihan operator untuk menyimpan key (di luar repo, akses hanya operator). `__STAGING_KEY_FILE__` dan `__PRODUCTION_KEY_FILE__` adalah path private key lokal yang berbeda, di dalam direktori tersebut. `__STAGING_PUBLIC_KEY_BODY__` dan `__PRODUCTION_PUBLIC_KEY_BODY__` adalah field base64 dari file `.pub` masing-masing, tanpa tipe `ssh-ed25519` atau comment. `__VERIFIED_KNOWN_HOSTS_FILE__` adalah path file host key yang telah diverifikasi. Jangan menyalin private key ke server.

```bash
mkdir -p __KEY_DIR__
chmod 700 __KEY_DIR__
ssh-keygen -t ed25519 -N '' -C __APP_SLUG__-staging-ci -f __STAGING_KEY_FILE__
ssh-keygen -t ed25519 -N '' -C __APP_SLUG__-production-ci -f __PRODUCTION_KEY_FILE__
```

Tambahkan **public key** masing-masing (bukan private) ke file root-owned `/var/lib/platform-cd-user/.ssh/authorized_keys` tanpa menghapus entri existing:

```text
restrict,command="/usr/bin/sudo -n /opt/platform-cd/bin/entry.py __APP_SLUG__ staging" ssh-ed25519 __STAGING_PUBLIC_KEY_BODY__ __APP_SLUG__-staging-ci
restrict,command="/usr/bin/sudo -n /opt/platform-cd/bin/entry.py __APP_SLUG__ production" ssh-ed25519 __PRODUCTION_PUBLIC_KEY_BODY__ __APP_SLUG__-production-ci
```

Home dan `.ssh` root-owned 0755, authorized_keys 0644, user tidak masuk Docker/sudo group. `visudo -c`, cek effective SSH config, dan pastikan key tidak bisa menjalankan arbitrary shell/forwarding. Verifikasi fingerprint host via trusted server (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`) dan cocokkan dengan hasil `ssh-keyscan` sebelum simpan known_hosts. Jangan disable StrictHostKeyChecking. File known_hosts berikut adalah hasil yang sudah diverifikasi, bukan scan yang belum diverifikasi.

Buat environments `staging`, `production` dan `deployment-records` pada app repo di GitHub Settings; batasi deployment branch main. Jangan mencabut organizational approval tanpa izin. Untuk production automatic, approval policy harus mengizinkan auto promotion secara eksplisit.

**Workstation / root app repo:**

```bash
gh variable set CD_HOST --env staging --body __CD_HOST__
gh variable set CD_HOST --env production --body __CD_HOST__
gh variable set CD_PORT --env staging --body __SSH_PORT__
gh variable set CD_PORT --env production --body __SSH_PORT__
gh secret set CD_SSH_KEY --env staging < __STAGING_KEY_FILE__
gh secret set CD_SSH_KEY --env production < __PRODUCTION_KEY_FILE__
gh secret set CD_KNOWN_HOSTS --env staging < __VERIFIED_KNOWN_HOSTS_FILE__
gh secret set CD_KNOWN_HOSTS --env production < __VERIFIED_KNOWN_HOSTS_FILE__
```

Ganti host dan port SSH dengan aktual. Nama `CD_HOST`, `CD_PORT`, `CD_SSH_KEY`, `CD_KNOWN_HOSTS` dan environment adalah kontrak platform, bukan placeholder. Environment key scope terpisah. Tidak ada GitHub PAT atau token registry push pada server.

### A8 Daftarkan verifier dan deployment records

**Workstation / root app repo:** ambil ID workflow dan exact job names dari main run sukses A4. Jangan mengambil ID dari reference app. Jika membuka sesi baru, isi `RUN_ID` dengan run yang benar.

```bash
gh api repos/__GITHUB_OWNER__/__GITHUB_REPO__/actions/workflows/ci.yaml --jq '.id'
gh run view "$RUN_ID" --json jobs --jq '.jobs[] | {name,conclusion}'
```

Atur repo variables (`__WORKFLOW_ID__` adalah angka dari command di atas; nama variable `CD_*` tetap).

```bash
gh variable set CD_APPLICATION --body __APP_SLUG__
gh variable set CD_IMAGE_REPOSITORY --body docker.io/__REGISTRY_NAMESPACE__/__IMAGE_NAME__
gh variable set CD_RELEASE_WORKFLOW_ID --body __WORKFLOW_ID__
gh variable set CD_REQUIRED_JOBS --body '["Backend / Go CI","Frontend / Node.js CI","Source Security / Filesystem security scan","Container / Build / Container Build & Security","Container / Artifact Attestation","Container / Release metadata","Build and Test / Required validation"]'
```

Daftar JSON di atas adalah contoh exact job names untuk caller Go + Node; cocokkan dengan output main aktual sebelum set. Jika mengubah stack atau job names, ubah daftar JSON agar meliputi seluruh gate yang memang wajib. Jangan memasukkan PR-only plan, delivery/record jobs, atau mengurangi checks saat gagal. Verifier memeriksa metadata, main freshness, source repo/ref, exact run attempt, jobs dan signed provenance.

**Lokasi:** root infra repo. Mulai dari branch baru sebelum membuat manifest.

```bash
git switch main
git pull --ff-only
git switch -c feat/__APP_SLUG__-records
```

Buat `deployments/__APP_SLUG__/staging.yaml` dan `production.yaml` melalui protected human PR. Field layout di bawah mengikuti pola manifest source historis; sesuaikan schema validation live sebelum merge. Baseline digest/revision harus actual runtime terverifikasi (A6); `sequence: 0` hanya sebelum transaksi pertama. Bila active evidence sudah ada, gunakan sequence aktual, bukan 0.

**File: `deployments/__APP_SLUG__/staging.yaml`**

```yaml
application: __APP_SLUG__
environment: staging
deployment_project: __STAGING_PROJECT__
deployment_directory: __STAGING_DIR__
deployment_image: "docker.io/__REGISTRY_NAMESPACE__/__IMAGE_NAME__@sha256:__RELEASE_DIGEST_HEX__"
deployment_revision: "__RELEASE_SOURCE_SHA__"
deployment_sequence: 0
deployment_port: __STAGING_PORT__
deployment_health_path: __HEALTH_PATH__
database_adapter: sqlite
```

**File: `deployments/__APP_SLUG__/production.yaml`**

```yaml
application: __APP_SLUG__
environment: production
deployment_project: __PRODUCTION_PROJECT__
deployment_directory: __PRODUCTION_DIR__
deployment_image: "docker.io/__REGISTRY_NAMESPACE__/__IMAGE_NAME__@sha256:__RELEASE_DIGEST_HEX__"
deployment_revision: "__RELEASE_SOURCE_SHA__"
deployment_sequence: 0
deployment_port: __PRODUCTION_PORT__
deployment_health_path: __HEALTH_PATH__
database_adapter: sqlite
```

Jangan commit placeholder; periksa exact schema field dengan [platform-infra](https://github.com/Rizz404/platform-infra). Daftarkan manifest sebelum mengaktifkan record writer. Bot hanya memperbarui record fields, tidak memilih image deployment atau mendaftarkan aplikasi.

```bash
git add deployments/__APP_SLUG__/staging.yaml deployments/__APP_SLUG__/production.yaml
git commit -m "feat(infra): register __APP_SLUG__ deployment records"
git push -u origin HEAD
gh pr create --base main --fill
gh pr checks --watch --interval 10
```

Merge hanya jika validation dan guard lulus. GitHub App untuk records harus terpasang hanya pada infra repo yang dituju, dengan contents dan pull requests read/write, metadata read. Atur guard sesuai actual App bot login, allowlist perubahan record, protected main, squash merge tanpa bypass. Jika independent approval wajib, record PR tidak bisa dianggap auto-merged sampai approved. Key App repo-wide, bukan path-limited; operator harus mengontrol semua consumer yang menerima key.

**Workstation / root app repo:**

```bash
gh variable set CD_APPLICATION --env deployment-records --body __APP_SLUG__
gh variable set CD_IMAGE_REPOSITORY --env deployment-records --body docker.io/__REGISTRY_NAMESPACE__/__IMAGE_NAME__
gh variable set CD_INFRA_OWNER --env deployment-records --body __INFRA_OWNER__
gh variable set CD_INFRA_REPOSITORY --env deployment-records --body __INFRA_REPO__
gh variable set CD_BOT_LOGIN --env deployment-records --body '__BOT_SLUG__[bot]'
gh variable set CD_APP_CLIENT_ID --env deployment-records --body __APP_CLIENT_ID__
gh secret set CD_APP_PRIVATE_KEY --env deployment-records
```

`__BOT_SLUG__` adalah slug App yang menghasilkan login bot, suffix `[bot]` tetap. `__APP_CLIENT_ID__` adalah Client ID aktual, bukan Installation ID. Nama variables dan secret mengikuti contract. Isi PEM melalui prompt/secure pipe, jangan print. Bila records belum siap, pertahankan CI-only dan selesaikan registration; jangan menjalankan caller record tanpa credential. Tidak perlu rebuild shared workflows untuk setiap app.

### A9 Implementasi CD callers

**Lokasi:** root app repo. Buat branch dari main terbaru sebelum mengedit.

```bash
git switch main
git pull --ff-only
git switch -c feat/shared-delivery
```

Di `.github/workflows/ci.yaml`, ganti seluruh job `delivery` dengan blok berikut di bawah `jobs:` (indent `delivery:` dua spasi, dan field anak empat spasi; job lain tetap). Gunakan manual policy terlebih dahulu; ini auto staging dan manual production.

```yaml
  delivery:
    name: Delivery
    needs: [container, test]
    if: >-
      ${{ !cancelled() &&
          github.event_name == 'push' &&
          github.ref == 'refs/heads/main' &&
          needs.container.result == 'success' &&
          needs.test.result == 'success' }}
    permissions:
      contents: read
      actions: read
      attestations: read
      id-token: write
    uses: Rizz404/platform-workflows/.github/workflows/delivery.yaml@__PLATFORM_SHA__
    with:
      policy: manual
      metadata: ${{ needs.container.outputs.metadata }}
      records: true
    secrets:
      CD_SSH_KEY: ${{ secrets.CD_SSH_KEY }}
      CD_KNOWN_HOSTS: ${{ secrets.CD_KNOWN_HOSTS }}
      CD_APP_PRIVATE_KEY: ${{ secrets.CD_APP_PRIVATE_KEY }}
```

Salin tiga file berikut ke `.github/workflows/`, lalu ganti `__PLATFORM_SHA__` pada semua baris `uses:` dengan SHA dari A1. File ini generic dan tidak menyimpan nama aplikasi, host, digest, atau run ID.

- [deploy-production.yaml](../examples/phase16/deploy-production.yaml)
- [rollback-production.yaml](../examples/phase16/rollback-production.yaml)
- [sync-deployment-record.yaml](../examples/phase16/sync-deployment-record.yaml)

Setelah file siap:

```bash
git add .github/workflows/ci.yaml .github/workflows/deploy-production.yaml .github/workflows/rollback-production.yaml .github/workflows/sync-deployment-record.yaml
git commit -m "ci(delivery): enable verified staging and manual promotion"
git push -u origin HEAD
gh pr create --base main --fill
gh pr checks --watch --interval 10
```

Setelah checks lulus, merge dan pantau main run. Expected staging deployment success, backup, schema/runtime/dependency gates dan staging record success; production belum dipromote. Dengan `stop_after_promotion`, staging hidup sampai promote, atau dimatikan timer setelah 1 jam; `deploy-production.yaml` menyalakannya lagi. Jika stage gagal atau pending, berhenti. Pastikan active evidence dan release record sesuai. Uji wrong-scope authorization, failed candidate/recovery dan schema compatibility di lab terisolasi sebelum production. Jangan gunakan production untuk negative test.

### A10 Pilot production dan automatic deployment

Set `promotion_enabled: true` pada production JSON hanya setelah staging evidence, production baseline, schema compatibility, backup/recovery readiness, business smoke dan operator approval terpenuhi. Ubah file root secara atomik di bawah lifecycle lock, tanpa active/pending transaction, dan tambahkan public HTTPS health URL yang telah diuji. Jangan edit active evidence. Production promotion memerlukan staged release yang masih fresh dan compatible. Bila schema tidak kompatibel, gunakan planned maintenance dan backup; jangan auto DB restore.

**Workstation / root app repo / main:**

```bash
gh workflow run deploy-production.yaml --ref main
gh run list --workflow deploy-production.yaml --branch main --limit 3
```

Pantau run aktual. Expected same verified staged digest di production, record PR sukses, health/public URL lulus. Previous verified release baru tersedia setelah transaksi berikutnya dengan release berbeda. Jangan membuat previous evidence manual untuk baseline.

Setelah pilot, backup dan lab recovery lulus, buat PR baru: ganti `policy: manual` menjadi `policy: automatic` saja; pertahankan mappings dan gates. `force-full: true` dapat dipertahankan; fast path optional setelah stable aggregate required dan allowlist review. Jangan mengaktifkan skip luas.

```bash
git switch main
git pull --ff-only
git switch -c ci/automatic-production
```

Edit `ci.yaml`, lalu:

```bash
git add .github/workflows/ci.yaml
git commit -m "ci(delivery): enable automatic production promotion"
git push -u origin HEAD
gh pr create --base main --fill
gh pr checks --watch --interval 10
```

Merge jika checks lulus. Setelah merge: full CI, published immutable image, attestation, staging, gates, automatic production, protected record updates. Tidak ada input digest/run ID atau dispatch manual. Buat satu normal feature PR berikutnya untuk membuktikan release baru dengan digest berbeda dan previous release yang eligible. Jangan memalsukan feature atau merusak production untuk test.

### A11 Monitoring dan final acceptance

Tambahkan target HTTPS dan metrics bila diperlukan melalui konfigurasi monitoring yang sudah dikelola operator. Gunakan [centralized-monitoring](https://github.com/Rizz404/centralized-monitoring) dan [centralized-monitoring-deployment](https://github.com/Rizz404/centralized-monitoring-deployment) jika akses tersedia. Gunakan network/alias yang sesuai, jangan expose metrics secara publik, validate Prometheus/Alertmanager config sebelum apply. Lihat [panduan setup server](DEPLOYMENT.md) untuk reverse proxy dan TLS. Jangan membuat stack monitoring baru per app.

**Server / root:**

Staging dengan `stop_after_promotion` mati setelah promote, jadi hanya production yang diperiksa di sini.

```bash
curl -fsS __PRODUCTION_LOCAL_HEALTH_URL__
curl -fsS __PRODUCTION_PUBLIC_HEALTH_URL__
```

Gunakan endpoint Prometheus/Grafana aktual, bukan port host referensi yang diasumsikan. Periksa `up`, `probe_success`, target yang diharapkan dan Grafana health; hasil kosong bukan PASS. Health tidak menggantikan business smoke.

**Server / root:** verifikasi active/previous release, backup checksum, no pending dan runtime identity. Berikut script verifikasi berdasarkan interface runtime yang tersedia. Script tidak mengubah release atau state, tetapi menyalakan staging sementara bila sedang mati; simpan/eksekusi hanya setelah dua release berbeda telah berhasil dan previous evidence tersedia. Jika runtime interface berubah, review terlebih dahulu.

```python
import sys, json, fcntl, subprocess
from pathlib import Path
sys.path.insert(0, '/opt/platform-cd/bin')
import transaction as tx
app = '__APP_SLUG__'
base = Path('/var/lib/platform-cd') / app
with (base / 'lifecycle.lock').open('r') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    releases = []
    for env in ('staging', 'production'):
        state = base / env
        c = json.loads(Path(f'/opt/platform-cd/config/{app}/{env}.json').read_text())
        assert not (state / 'pending.json').exists()
        active = json.loads((state / 'active.json').read_text())
        previous = json.loads((state / 'previous.json').read_text())
        # Staging may be stopped between deployments; start it only for this check.
        stopped = env == 'staging' and not tx.running(c)
        try:
            if stopped: tx.start(c)
            tx.verify_active(c, active)
        finally:
            if stopped: tx.stop(c)
        assert previous['status'] == 'verified'
        assert previous['release']['image'] != active['release']['image']
        assert previous['schema'] == active['schema']
        tx.image_id(previous['release']['image'])
        for evidence in (active, previous):
            backup = Path('/var/backups') / app / evidence['backup_id']
            subprocess.run(['sha256sum', '-c', '--status', 'SHA256SUMS'], cwd=backup, check=True)
        releases.append(active['release'])
        print(env, active['sequence'], active['release']['source_sha'], active['release']['image'])
    assert releases[0] == releases[1]
print('PASS: runtime and backup verification')
```

Jalankan dengan `python3` as root. Jika approved schema compatibility khusus diperlukan, equality di script ini tidak cukup; audit policy aktual, jangan melewati assertion. Cocokkan tiga field output per env dengan manifest infra main. Backup checksum bukan full restore rehearsal.

- [ ] PR dan main checks lulus, no publish/deploy dari PR.
- [ ] Exact immutable artifact dan attestation, scoped credentials, no duplicate trigger.
- [ ] Staging dan production menerima release yang sama, health/business smoke lulus.
- [ ] Backup/schema/runtime/dependency gates, no pending.
- [ ] Previous verified compatible image tersedia, recovery lab lulus.
- [ ] Records cocok dengan runtime, monitoring dan HTTPS probe lulus.
- [ ] Normal merge berikutnya otomatis mencapai production tanpa input manual.

Jika semua relevan PASS, onboarding server selesai. Simpan run ID, source SHA, digest dan sequence untuk audit; tidak digunakan sebagai input deployment rutin. Onboarding kurang dari satu jam dan one-command greenfield bootstrap belum terbukti.

## Operasi setelah onboarding

Normal developer flow: feature branch, commit Conventional Commits, PR, checks, squash merge. Mode automatic mengurus staging, production dan records setelah merge. Jangan dispatch production tambahan pada normal automatic flow.

| Operasi | Command dari root app repo |
|---|---|
| Lihat main runs | `gh run list --workflow ci.yaml --branch main` |
| Manual promotion bila diperlukan | `gh workflow run deploy-production.yaml --ref main` |
| Sync record production (tanpa redeploy) | `gh workflow run sync-deployment-record.yaml --ref main -f target=production` |
| Rollback production (operator-approved) | `gh workflow run rollback-production.yaml --ref main` |

**Mengaktifkan lewati CI untuk perubahan non-app.** Lakukan setelah onboarding stabil. Contoh caller sudah memuat job dan kondisi yang diperlukan; yang diubah hanya `force-full: false` dan `non-app-paths`. Aturan lengkap ada di [Perubahan non-app](ARCHITECTURE.md#perubahan-non-app).

1. Isi `non-app-paths` hanya dengan file yang terbukti tidak dibaca COPY/`.dockerignore`, `go:embed`, import, script build, test, lint, code generation, dan deploy. Periksa `git ls-tree -r origin/main`, bukan hanya `*.md`. Untuk Tailwind v4, bandingkan CSS hasil build dengan dan tanpa file tersebut.
2. Repo tanpa delivery wajib mengisi `baseline-job` dengan job yang hanya sukses bila commit sudah tervalidasi.
3. Buktikan dengan satu PR non-app: check wajib tetap muncul, dan merge-nya tidak men-deploy.

Pembatalan: `force-full: true`, atau revert PR-nya.

**Update Dependabot.** Merge satu per satu setelah checks hijau dan tunggu delivery selesai, karena release ditolak bila main berubah di tengah proses.

Rollback hanya previous verified release yang schema-compatible, tidak restore DB otomatis. Jika pending transaction, timeout mutation atau schema berubah, hentikan dan reconcile evidence. Jangan edit digest, state, record manual, bypass checks, hapus volume atau global prune. Record failure dengan runtime sehat ditangani sync, bukan rebuild. Lihat [Pemulihan](OPERATIONS.md#pemulihan). Upgrade seluruh related caller pins secara konsisten, pilot dan regression dahulu.

## Jalur B PaaS

Ganti `__PLATFORM_SHA__` dengan SHA rilis stabil terbaru, lihat [A1](#a1-prasyarat-dan-identitas-project). Input Node.js dijelaskan di [Package manager Node.js](#package-manager-nodejs).

Gunakan shared CI yang sama sesuai stack; deployment authority adalah provider native atau custom workflow, bukan kedua-duanya. Template di bawah memakai pola frontend non-container bila target tidak membutuhkan OCI image. Provider-specific deployment belum diuji end-to-end pada baseline. Verifikasi feature dan entitlement provider sebelum production.

### B1 CI tanpa container

**Root repo aplikasi frontend:** gunakan branch dan ruleset dari [A1/A4](#jalur-a-server-siap), tetapi buat hanya caller berikut untuk Node.js. Asumsi root package.json, lockfile package manager yang dipilih, scripts lint/test/build dan `__NODE_VERSION__` yang dipilih sesuai source/provider. Jika frontend berada di subdirectory, sesuaikan working-directory. Jangan gunakan Dockerfile/OCI credentials/shared SSH untuk frontend non-container. Untuk Go/Java sesuaikan language job dan aggregate dependencies.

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

## CI tanpa deployment

Gunakan [A3](#a3-implementasi-ci) untuk OCI release dengan policy `ci-only` dan `records: false`; berhenti setelah [A4](#a4-pr-pertama-dan-image-release) lulus (bootstrap operator tidak diperlukan). Jika tidak membutuhkan OCI, salin contoh [tanpa container](#tanpa-container), atau gunakan [B1](#b1-ci-tanpa-container). Library, CLI, mobile app dan static artifact tidak harus menggunakan Docker. Untuk container build-only tanpa publication/attestation, gunakan kontrak [container-build.yaml](../.github/workflows/container-build.yaml) yang sesuai; jangan berpura-pura memiliki release metadata. Reference CI-only: [platform-serverless-lab](https://github.com/Rizz404/platform-serverless-lab) (akses sesuai repository).

Self-hosted runner hanya untuk repository private; jangan pakai pada repository public karena pull request bisa menjalankan kode apa pun di mesin tersebut. Hanya [pr-plan.yaml](../.github/workflows/pr-plan.yaml), [source-security.yaml](../.github/workflows/source-security.yaml), dan [ci-gate.yaml](../.github/workflows/ci-gate.yaml) yang menerima input `runner` (default `ubuntu-24.04`); workflow `ci-*` berjalan di runner GitHub dan job lokal memakai `runs-on` sendiri.

Expected protected PR/main validation, artifact bila perlu, tidak ada deploy credential atau accidental production trigger. Tidak perlu infra, SSH, records, DB adapter. Tambahkan deployment path kemudian jika dibutuhkan.

### Tanpa container

[ci-only.yaml](../examples/phase16/ci-only.yaml) memakai [urutan job standar](#urutan-job-standar) tanpa `container` dan `delivery`. Job `test` mengirim `container-required: none` tanpa `container-result`. Contoh tersebut masih `force-full: true`; untuk melewati perubahan non-app, set `force-full: false`, isi `non-app-paths`, dan pertahankan `baseline-job: Build and Test / Required validation`.

## Repository private tanpa attestation

[container-release-private.yaml](../.github/workflows/container-release-private.yaml) merilis image ke `ghcr.io` dengan bukti GitHub run. Buktinya lebih lemah daripada signed attestation (lihat [Rilis dan verifikasi](ARCHITECTURE.md#rilis-dan-verifikasi)). Kode host di `platform-infra` sudah mendukungnya, tetapi belum ada contoh caller, dan pemasangan serta pengujian di host tidak bisa diverifikasi.

1. Job pemanggil memberi `contents: read` dan `packages: write`, mengisi `application` dan `image-name: ghcr.io/<owner>/<image>`, dengan `publish` hanya pada push ke `main`. Beberapa aplikasi dalam satu repository memakai satu job per aplikasi.
2. Ke `delivery.yaml`, kirim `release-evidence: github-run`, `application`, `image-repository`, `required-jobs` (JSON array yang memuat dua job rilis aplikasi itu, lihat [API](API.md#container-release-privateyaml)), dan `metadata`. `flash` tidak didukung.
3. Buat environment `<application>-staging` dan `<application>-production` berisi secret dan variable deployment. `CD_RELEASE_WORKFLOW_ID` tetap dipakai; `deployment-records` tetap satu environment.
4. Pada workflow manual (promote, rollback, sync record), teruskan input yang sama; contoh di `examples/phase16/` belum memuatnya.
5. Di host: pasang runtime `platform-infra` versi yang mendukung schema version 2, set `release_evidence: "github-run"` pada konfigurasi staging dan production, dan login `ghcr.io` sebagai `root` dengan akses baca.

Pin `container-release-private.yaml` dan workflow deployment ke commit SHA yang sama, karena verifier mencocokkannya. `image-scan.yaml` tidak bisa dipakai untuk image private; scan dilakukan sebelum publish.

## Penyesuaian stack dan package manager

### Package manager Node.js

`ci-node.yaml` memilih toolchain melalui input `package-manager` (default `npm`) dan `package-manager-version`. Versi wajib exact `X.Y.Z` (bukan range atau `latest`) dan wajib diisi kecuali untuk npm. Node.js selalu dipasang karena script lint/test/build berjalan di Node.

| `package-manager` | Lockfile wajib | Install | Audit | Dependabot ecosystem |
|---|---|---|---|---|
| `npm` | `package-lock.json` | `npm ci` | `npm audit --audit-level=high` | `npm` |
| `bun` | `bun.lock` (`bun.lockb` ditolak) | `bun install --frozen-lockfile` | `bun audit --audit-level=high` | `bun` |
| `pnpm` | `pnpm-lock.yaml` | `pnpm install --frozen-lockfile` | `pnpm audit --audit-level high` | `npm` |
| `yarn` (4+) | `yarn.lock` | `yarn install --immutable` | `yarn npm audit --all --recursive --severity high` | `npm` |

Aplikasi wajib mendefinisikan script `lint` (bila `run-lint: true`), `test` (bila `run-tests: true`) dan `build`; workflow memanggil `<package-manager> run <script>`. Yarn Classic (1.x) tidak didukung. Untuk Yarn, `nodeLinker: node-modules` di `.yarnrc.yml` adalah pola yang diuji regression; Plug'n'Play belum diuji di CI. Dependency graph GitHub belum membaca `bun.lock`, sehingga Dependabot alerts tidak melihat dependency transitif Bun; gate keamanan tetap `bun audit` dan Trivy di `source-security`. Status Dependabot untuk ecosystem lain belum diperiksa ulang pada revisi ini.

Dockerfile [A2](#a22-dockerfile-dan-konfigurasi-build) memakai `npm ci`. Bila onboarding server memakai package manager lain, ganti juga install/build di stage frontend Dockerfile dengan command frozen yang sama.

### .NET

[ci-dotnet.yaml](../.github/workflows/ci-dotnet.yaml), contoh [dotnet-ci.yaml](../examples/phase16/dotnet-ci.yaml). Input ada di [API](API.md#ci-dotnetyaml). Sebelum dipakai:

- Setiap project di solution wajib punya `packages.lock.json`: set `RestorePackagesWithLockFile` ke `true` di `Directory.Build.props`, jalankan `dotnet restore`, lalu commit. Isi `dotnet-version` dengan versi SDK yang menghasilkan lockfile.
- Jalankan `dotnet format` dan commit hasilnya.
- Solution tanpa project test: `run-tests: false`.
- Test yang butuh SQL Server: isi `sql-server-env` dengan nama variabel yang dibaca test. Nilainya connection string SQL authentication tanpa `Database`.

`platform-infra` tidak punya adapter SQL Server (backup dan fingerprint schema), jadi aplikasi yang memakai SQL Server di production berhenti di CI.

### Flutter

CI: [ci-flutter.yaml](../.github/workflows/ci-flutter.yaml), contoh [flutter-ci.yaml](../examples/phase16/flutter-ci.yaml). Commit `pubspec.lock`, pakai `flutter-version` yang menghasilkannya, dan format semua file `.dart`. Nilai `test-env` harus sintetis.

Rilis Android: [release-flutter.yaml](../.github/workflows/release-flutter.yaml), contoh [flutter-release.yaml](../examples/phase16/flutter-release.yaml). Syarat tag, signing, dan secret ada di [API](API.md#release-flutteryaml). Hasilnya draft release yang dipublikasikan manual setelah APK diperiksa. Rilis iOS tidak didukung.

### Penyesuaian stack

Gunakan satu caller utama [A3](#a3-implementasi-ci) dan sesuaikan language jobs, `needs`, condition, aggregate results, exact required-job names, image build/health dan database contract. Jangan mengharuskan semua stack punya 12 atau 16 file. Template bukan pengganti test contract aplikasi.

| Kebutuhan | Referensi langsung | Penyesuaian |
|---|---|---|
| Go saja | [ci-go.yaml](../.github/workflows/ci-go.yaml) | Hapus frontend job dan seluruh referensinya, sesuaikan Dockerfile |
| Node saja | [ci-node.yaml](../.github/workflows/ci-node.yaml) | `package-manager` dan versinya (lihat [Package manager Node.js](#package-manager-nodejs)), working dir, tests, build |
| Java | [ci-java.yaml](../.github/workflows/ci-java.yaml) | Java/Maven version dan Maven-aware source scan |
| .NET | [ci-dotnet.yaml](../.github/workflows/ci-dotnet.yaml) | Lihat [.NET](#net) |
| Flutter | [ci-flutter.yaml](../.github/workflows/ci-flutter.yaml) | Lihat [Flutter](#flutter) |
| PHP/Laravel | [ci-php.yaml](../.github/workflows/ci-php.yaml), contoh [php-ci.yaml](../examples/phase16/php-ci.yaml) | `composer.lock` wajib; script Composer `lint` dan `test` (atau matikan lewat `run-lint`/`run-tests`); `node-version` bila test butuh manifest Vite; `composer audit` juga gagal pada package yang sudah abandoned; health `/up`. Jalur server hanya SQLite atau tanpa database: migration Laravel di PostgreSQL belum didukung executor |
| DB/cache external | [compose.ci-smoke.yaml](https://github.com/Rizz404/portfolio-api/blob/a6335d031448707fcf7a2eec6778206cdb35eee2/compose.ci-smoke.yaml) | Disposable CI DB/cache, dummy credentials, `APP_IMAGE`, `pull_policy: never`, health dependency; gunakan reusable input smoke-compose-file sesuai kontrak |
| PostgreSQL/Flyway | [Portfolio deployment files](https://github.com/Rizz404/portfolio-api/tree/a6335d031448707fcf7a2eec6778206cdb35eee2) | `database: postgresql-flyway`, `database_service`, `dependency_services`, isolated DB, backup/schema gate; Flyway fingerprint bukan structural diff |
| PostgreSQL/goose | [inventory-api](https://github.com/Rizz404/inventory-api) | `database: postgresql-goose`, `database_service`, `dependency_services`, isolated DB, backup/schema gate |
| Tanpa database | [inventory-web](https://github.com/Rizz404/inventory-web) | `database: stateless`, hapus field SQLite, volume dan env DB |
| Internal metrics | [compose.monitoring.yaml](https://github.com/Rizz404/portfolio-api/blob/a6335d031448707fcf7a2eec6778206cdb35eee2/compose.monitoring.yaml) | Network/alias sesuai actual monitoring; overlay optional |
| Dependency review | [dependency-review.yaml](https://github.com/Rizz404/portfolio-api/blob/a6335d031448707fcf7a2eec6778206cdb35eee2/.github/workflows/dependency-review.yaml) | Cek entitlement dan dependency graph, bukan pengganti scan |

`compose.release.yaml` dibuat executor, bukan file template developer. `compose.identity.yaml` pada LRC khusus storage migration existing, bukan kewajiban app baru. Perubahan Compose di Git tidak otomatis disalin ke host pada image deploy; perubahan runtime contract memerlukan operator review, lifecycle lock, backup, effective config comparison dan target update. Jangan menyalin ports/networks/volumes/secrets/reference app identity. Untuk bahasa/database yang belum tersedia, buat reusable module/adapter dengan regression tests sebelum full CD; mulai CI-only bila perlu.

## Pemecahan masalah

| Gejala | Penyebab dan tindakan |
|---|---|
| Run hijau tetapi ada warning `skipped` | Layanan pihak ketiga tidak terjangkau sehingga audit atau scan tidak berjalan. Jalankan ulang. Lihat [gangguan layanan pihak ketiga](ARCHITECTURE.md#gangguan-layanan-pihak-ketiga) |
| `package-manager-version must be an exact version` | Isi versi `X.Y.Z` untuk Bun, pnpm, atau Yarn |
| `required job not successful: <nama>` | Nama di `CD_REQUIRED_JOBS` tidak sama persis dengan nama job di run `main` |
| `superseded release` | `main` sudah bergerak. Rilis dari run terbaru |
| `CD_KNOWN_HOSTS does not contain the deployment host` | Entri harus memakai `CD_HOST` (format `[host]:port` bila port bukan 22) |
| Job plan selalu menjalankan semuanya | Beri `actions: read`, periksa `non-app-paths`, dan baca pesan `Could not prove` di log |
| Record PR gagal tetapi runtime sehat | Jalankan sync record, lihat [pemulihan](OPERATIONS.md#pemulihan) |
