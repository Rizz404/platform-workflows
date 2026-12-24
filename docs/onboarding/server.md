# Onboarding: server Docker Compose

Untuk agent: selesaikan dulu [Implementing CI/CD From This Repository](../../README.md#implementing-cicd-from-this-repository). Jangan mengubah apa pun sebelum pemilik menyetujui rencana.

Untuk aplikasi pada host yang shared runtime-nya sudah siap. Jika host belum siap, mulai dari [Server Setup Guide](../server-setup.md). Contoh memakai pola Go + React + SQLite; untuk stack lain, lihat [Penyesuaian stack](stack.md). Template aplikasi baru ini belum pernah dijalankan end-to-end, jadi verifikasi setiap langkah.

## Aturan membaca template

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

## Jalur A Server siap

### A1 Prasyarat dan identitas project

**Lokasi:** root repository aplikasi sendiri. Command workstation menggunakan Bash (Linux, macOS atau WSL), bukan path komputer tertentu. Command server menggunakan Bash melalui SSH dengan hak root yang disetujui; gunakan `sudo` sesuai kebijakan host. GitHub CLI sudah login, Git dan Python 3 tersedia; Ansible hanya di control node. Gunakan shell lain dengan adaptasi sintaks.

Siapkan GitHub repository dengan main, registry Docker Hub, izin attestation yang dibutuhkan, server yang telah lulus [Server Setup Guide](../server-setup.md), domain production dan akses operator infra. Lindungi workflow, environment, credentials dan main. Contoh hanya untuk project/operator dalam satu trust boundary; jangan memberikan shared GitHub App key kepada tenant yang tidak dipercaya.

Isi lembar identitas berikut sebelum membuat file. Simpan nilai non-secret sebagai catatan kerja pribadi agar setiap langkah memakai nilai yang sama. Jangan commit catatan yang berisi credentials.

| Placeholder | Isi dan aturan |
|---|---|
| `__APP_SLUG__` | Slug aplikasi yang stabil, huruf kecil/angka/hyphen sesuai validasi infra; bukan nama display. |
| `__GITHUB_OWNER__`, `__GITHUB_REPO__` | Owner dan nama repository GitHub aktual. Tidak harus sama dengan slug. |
| `__REGISTRY_NAMESPACE__`, `__REGISTRY_USERNAME__`, `__IMAGE_NAME__` | Namespace, akun login registry dan nama image aktual; akun login tidak selalu sama dengan namespace. |
| `__BACKEND_DIR__`, `__FRONTEND_DIR__` | Path relatif terhadap root repo; gunakan `.` bila source ada di root. |
| `__GO_VERSION__`, `__NODE_VERSION__` | Versi toolchain sesuai source/lockfile dan CI. Untuk Go, pilih patch terbaru: `ci-go` menjalankan `govulncheck` dan gagal bila standard library versi tersebut memiliki kerentanan yang terjangkau. |
| `__NODE_PACKAGE_MANAGER__`, `__NODE_PACKAGE_MANAGER_VERSION__` | `npm`, `bun`, `pnpm` atau `yarn` (4 atau lebih baru) sesuai lockfile, dan versi exact `X.Y.Z` yang sama dengan lokal/provider. Untuk `npm`, hapus baris versi. Lihat [Package manager Node.js](stack.md#package-manager-nodejs). |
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

Bagian ini mengajarkan struktur file, bukan mewajibkan nama direktori atau stack. Satu pola yang dipakai sampai production adalah build frontend Node/npm, build backend Go, runtime Alpine dengan SQLite. Source dan tests harus sudah ada. Jika berbeda, pilih bagian yang relevan dari [Penyesuaian stack](stack.md#penyesuaian-stack). Untuk PostgreSQL/Redis, tambahkan disposable Compose smoke dan database adapter yang sesuai; jangan memakai kontrak SQLite.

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

**File: `.github/workflows/ci.yaml`**. Mulai dengan `policy: ci-only`, `records: false`, dan `force-full: true`. Ini satu caller lengkap untuk contoh utama; nantinya hanya policy dan mappings yang ditambahkan. Ganti registry namespace, image name, versi Go/Node, working directories, port dan health path menggunakan lembar A1. `context: .` dan `dockerfile: Dockerfile` mengikuti layout root template; sesuaikan jika berbeda. Job IDs, `needs`, output/secret mapping, permission, concurrency dan fail-closed gate adalah kontrak caller; jangan ubah sembarangan. `policy: ci-only` mencegah deployment awal. Untuk stack lain gunakan [Penyesuaian stack](stack.md#penyesuaian-stack), bukan menyalin kedua reference apps sekaligus. Nama job yang dipertahankan akan dipakai saat mendaftarkan verifier di A8.

Salin [go-node-ci.yaml](../../examples/phase16/go-node-ci.yaml), atau [java-ci.yaml](../../examples/phase16/java-ci.yaml) untuk Java, atau [php-ci.yaml](../../examples/phase16/php-ci.yaml) untuk PHP. Pada semua baris `uses:`, ganti `__PLATFORM_SHA__` dengan SHA dari A1. Untuk package manager selain npm, tambahkan `package-manager` dan `package-manager-version` pada `ci-node.yaml`. Untuk CI yang butuh DB atau cache, tambahkan `smoke-compose-file` pada job `container`.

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

Periksa metadata repository, exact main SHA, run ID/attempt, signer dan digest dari run sukses. Gunakan exact verified digest untuk bootstrap, bukan `latest`. Ini pekerjaan awal operator, bukan input manual setiap deploy berikutnya. Jika registry private, auth pull/read dengan credential minimal. Jika artifact attestations tidak tersedia, jangan mengaktifkan verified CD ini; gunakan build-only/CI-only sampai prasyarat terpenuhi.

### A5 Registrasi infrastructure

**Lokasi:** root clone infra milik operator, berbasis [platform-infra](https://github.com/Rizz404/platform-infra). Repo private tidak otomatis tersedia untuk pengguna umum. Gunakan source/runtime/guard yang compatible. Inventory dan registration harus menunjuk host yang benar. Jika host belum siap, buka [Server Setup Guide](../server-setup.md).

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

Gunakan inventory satu host yang telah diregistrasikan mengikuti Server Setup Guide. Isi `__INVENTORY_FILE__` dan `__HOST_ALIAS__` dari inventory yang benar. Sesuaikan nama aktual dan validation repo, jangan melewati validation bila konvensi baru belum didukung.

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

Expected dua isolated healthy runtime, exact verified digest, DB siap dibackup. Ambil baseline DB backup dan uji restore di lab sebelum CD. Atur DNS, reverse proxy, TLS dan business smoke menggunakan Server Setup Guide; staging jangan diekspos publik tanpa authorization. Jangan membuat `active.json` atau `previous.json` sendiri. First shared transaction akan menghasilkan active evidence pertama. Baseline production ini belum membuktikan automatic delivery.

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

- [deploy-production.yaml](../../examples/phase16/deploy-production.yaml)
- [rollback-production.yaml](../../examples/phase16/rollback-production.yaml)
- [sync-deployment-record.yaml](../../examples/phase16/sync-deployment-record.yaml)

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

Tambahkan target HTTPS dan metrics bila diperlukan melalui konfigurasi monitoring yang sudah dikelola operator. Gunakan [centralized-monitoring](https://github.com/Rizz404/centralized-monitoring) dan [centralized-monitoring-deployment](https://github.com/Rizz404/centralized-monitoring-deployment) jika akses tersedia. Gunakan network/alias yang sesuai, jangan expose metrics secara publik, validate Prometheus/Alertmanager config sebelum apply. Lihat [Server Setup Guide](../server-setup.md) untuk reverse proxy dan TLS. Jangan membuat stack monitoring baru per app.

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

**Mengaktifkan lewati CI untuk perubahan non-app.** Lakukan setelah onboarding stabil. Contoh caller sudah memuat job dan kondisi yang diperlukan; yang diubah hanya `force-full: false` dan `non-app-paths`. Aturan lengkap ada di [Non-app changes](../../README.md#non-app-changes).

1. Isi `non-app-paths` hanya dengan file yang terbukti tidak dibaca COPY/`.dockerignore`, `go:embed`, import, script build, test, lint, code generation, dan deploy. Periksa `git ls-tree -r origin/main`, bukan hanya `*.md`. Untuk Tailwind v4, bandingkan CSS hasil build dengan dan tanpa file tersebut.
2. Repo tanpa delivery wajib mengisi `baseline-job` dengan job yang hanya sukses bila commit sudah tervalidasi.
3. Buktikan dengan satu PR non-app: check wajib tetap muncul, dan merge-nya tidak men-deploy.

Pembatalan: `force-full: true`, atau revert PR-nya.

**Update Dependabot.** Merge satu per satu setelah checks hijau dan tunggu delivery selesai, karena release ditolak bila main berubah di tengah proses.

Rollback hanya previous verified release yang schema-compatible, tidak restore DB otomatis. Jika pending transaction, timeout mutation atau schema berubah, hentikan dan reconcile evidence. Jangan edit digest, state, record manual, bypass checks, hapus volume atau global prune. Record failure dengan runtime sehat ditangani sync, bukan rebuild. Lihat [Operational Recovery](../../README.md#operational-recovery) untuk pemulihan. Upgrade seluruh related caller pins secara konsisten, pilot dan regression dahulu.
