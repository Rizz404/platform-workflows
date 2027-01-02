# Referensi reusable workflow

Semua workflow dipanggil dengan `uses: Rizz404/platform-workflows/.github/workflows/<file>@<commit SHA>`. Isi tabel diambil dari YAML di [`.github/workflows/`](../.github/workflows/). Cara memakainya ada di [GUIDE.md](GUIDE.md).

Permission di bawah adalah yang harus diberikan job pemanggil. Workflow yang dipanggil tidak bisa mendapat permission lebih dari itu.

- [ci-go](#ci-goyaml) · [ci-node](#ci-nodeyaml) · [ci-java](#ci-javayaml) · [ci-php](#ci-phpyaml) · [ci-dotnet](#ci-dotnetyaml) · [ci-flutter](#ci-flutteryaml)
- [source-security](#source-securityyaml) · [pr-plan](#pr-planyaml) · [ci-gate](#ci-gateyaml)
- [container-build](#container-buildyaml) · [container-release](#container-releaseyaml) · [container-release-private](#container-release-privateyaml) · [image-scan](#image-scanyaml) · [release-flutter](#release-flutteryaml)
- [delivery](#deliveryyaml) · [deploy](#deployyaml) · [rollback](#rollbackyaml) · [deployment-record](#deployment-recordyaml)

Runner: semuanya `ubuntu-24.04`. Hanya `pr-plan.yaml`, `source-security.yaml`, dan `ci-gate.yaml` yang bisa diganti lewat input `runner`; pakai label self-hosted hanya di repository private.

## ci-go.yaml

`go mod download`/`verify`, cek `gofmt`, `go vet`, `go test -cover` (dengan `-race` bila diminta), `go build`, `govulncheck`, lalu `git diff --exit-code`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `go-version` | string | wajib | Versi toolchain |
| `working-directory` | string | `.` | Folder berisi `go.mod` |
| `race` | boolean | `false` | Race detector; CGO aktif hanya untuk test |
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

## ci-dotnet.yaml

Cek `packages.lock.json` tiap project, `dotnet restore --locked-mode`, `dotnet format --verify-no-changes`, build Release, `dotnet test`, audit NuGet, lalu `git diff --exit-code`. Timeout 30 menit.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `dotnet-version` | string | wajib | Versi exact SDK yang menghasilkan lockfile |
| `solution` | string | wajib | Path `.slnx` atau `.sln`, relatif terhadap `working-directory` |
| `working-directory` | string | `.` | |
| `run-tests` | boolean | `true` | Jalankan `dotnet test` |
| `sql-server-env` | string | `""` | Nama variabel penerima connection string SQL Server sekali pakai selama test; kosong berarti tidak ada container |
| `skip` | boolean | `false` | Lewati tanpa mengubah nama check |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

Audit membaca laporan JSON `dotnet list package --vulnerable --include-transitive` dan gagal pada severity selain Low dan Moderate. Hasilnya terbatas pada data kerentanan yang dipublikasikan NuGet source yang dikonfigurasi. Connection string memakai user `sa` dan password acak, tanpa `Database`.

## ci-flutter.yaml

Wajib ada `pubspec.lock`. Menjalankan `flutter pub get --enforce-lockfile`, cek `dart format`, `flutter analyze`, `flutter test`, APK debug opsional, lalu `git diff --exit-code`. Tidak ada audit dependency; `pubspec.lock` dipindai `source-security.yaml`. Timeout 45 menit.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `flutter-version` | string | wajib | Versi exact `X.Y.Z` |
| `working-directory` | string | `.` | Folder berisi `pubspec.yaml` |
| `ref` | string | `""` | Ref yang di-checkout; kosong berarti commit pemicu |
| `test-env` | string | `""` | Isi `.env` sintetis; gagal bila `.env` di-track Git |
| `test-library-url` | string | `""` | URL https `tar.gz` berisi native library untuk test |
| `test-library-sha256` | string | `""` | Wajib bersama URL |
| `test-library-path` | string | `""` | File di dalam arsip yang disalin ke `lib/`; wajib bersama URL |
| `fatal-infos` | boolean | `true` | Info dari analyzer menggagalkan job |
| `build-apk` | boolean | `false` | Build APK debug |
| `java-version` | string | `21` | Java untuk build APK |
| `skip` | boolean | `false` | Lewati tanpa mengubah nama check |

Secret: tidak ada. Output: `commit` (SHA yang dites). Permission: `contents: read`. Artifact (7 hari): `golden-failures` saat gagal, `debug-apk` bila `build-apk`.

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
| `baseline-job` | string | `Delivery / production / Deploy or recover` | Satu nama job, atau JSON array nama job, yang semuanya harus sukses di satu run `main` sebelumnya |
| `flash-label` | string | `""` | Label PR untuk flash release; kosong berarti mati |
| `runner` | string | `ubuntu-24.04` | Label `runs-on`; self-hosted butuh git, python3, dan `gh` |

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
| `container-required` | string | wajib | Output `pr-plan.yaml`, atau `none` untuk repository tanpa container |
| `container-result` | string | `""` | Hasil job container; jangan diisi bila `none` (hasil selain kosong atau `skipped` menggagalkan gate) |
| `app-changed` | string | `""` | Hanya `false` yang mengizinkan test dan container di-skip |
| `runner` | string | `ubuntu-24.04` | Label `runs-on`; self-hosted butuh bash dan `jq` |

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
| `application` | string | `""` | Slug bila satu repository merilis beberapa aplikasi; memisahkan build cache dan nama artifact |
| `build-args` | string | `""` | Satu `NAME=value` per baris; bukan untuk secret |
| `smoke-without-shell` | boolean | `false` | Image tanpa shell: `USER` harus UID numerik non-root dan UID proses dicek dari host |

Secret: `registry-token` (opsional).

| Output | Isi |
|---|---|
| `image-tag` | Tag image |
| `image-digest` | `<image-name>@sha256:...`, hanya bila di-publish |

Permission: `contents: read`; tambah `packages: write` untuk publish ke `ghcr.io` (login memakai `github.token`, `registry-token` tidak dipakai).

Smoke test mensyaratkan proses di container bukan root. Pada mode Compose, service harus bernama `app`, memakai `APP_IMAGE`, dan port-nya di-publish ke `127.0.0.1`.

Dengan `go-binaries`, misalnya `'{"main":"./app/main.go"}'`, Dockerfile menyalin binary dari stage bernama `binaries`. Di CI stage itu diganti hasil kompilasi runner; `docker build` lokal tetap mengompilasi di dalam image. Package di-resolve dari `context`, yang harus berisi `go.mod`.

## container-release.yaml

`container-build.yaml` ditambah attestation dan release metadata. Secret sama; input sama kecuali `application`, `build-args`, dan `smoke-without-shell`, yang tidak diteruskan.

| Output | Isi |
|---|---|
| `image-tag`, `image-digest` | Sama dengan `container-build.yaml` |
| `attestation-id` | ID provenance |
| `metadata` | JSON release metadata (schema version 1) |

Attestation dan metadata hanya berjalan pada push ke `main` dengan `publish: true`, dan `image-name` harus diawali `docker.io/`.

Permission: `contents: read`, `id-token: write`, `attestations: write`.

## container-release-private.yaml

Untuk repository private tanpa artifact attestation: build lewat `container-build.yaml`, publish ke `ghcr.io`, lalu release metadata schema version 2 dengan bukti GitHub run. Tidak ada tanda tangan, jadi buktinya lebih lemah daripada `container-release.yaml`. Gagal di repository public.

Input: `application` (wajib, huruf kecil/angka/hyphen), `image-name` (wajib, `ghcr.io/<owner>/...`), serta `context`, `dockerfile`, `container-port`, `health-path`, `smoke-env`, `smoke-compose-file`, `smoke-without-shell`, `build-args`, `go-version`, `go-binaries`, dan `publish` dengan default seperti `container-build.yaml`. Tidak ada `flash`.

Secret: tidak ada. Output: `image-digest`, `metadata`. Permission: `contents: read`, `packages: write` (juga di pull request). Artifact: `release-metadata-<application>-<run>-<attempt>`, hanya pada push ke `main` dengan `publish: true`.

Job rilisnya bernama `<job pemanggil> / <application> / Build / Container Build & Security` dan `<job pemanggil> / <application> / Release metadata`; keduanya harus ada di `required-jobs` delivery.

## image-scan.yaml

Secret scan dan vulnerability scan (HIGH/CRITICAL) pada image yang sudah di-publish, untuk pemeriksaan yang dilewati flash release. `.trivyignore` milik caller berlaku. Tidak ada login registry, jadi image harus bisa dibaca publik; image `ghcr.io` dari repository private langsung ditolak.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `image` | string | wajib | Referensi image dengan digest |

Secret: tidak ada. Output: tidak ada. Permission: `contents: read`.

## release-flutter.yaml

Memanggil `ci-flutter.yaml` tanpa secret, lalu membangun APK release universal dan per ABI (`arm64-v8a`, `armeabi-v7a`, `x86_64`), memverifikasi signer, package, version, `minSdk`, ABI, dan `.env` yang dibundel, kemudian membuat **draft** GitHub release beserta `SHA256SUMS`. Release yang sudah ada tidak ditimpa.

Tag harus `vMAJOR.MINOR.PATCH`, sama dengan `version: MAJOR.MINOR.PATCH+BUILD` di `pubspec.yaml`; version dan build number harus lebih besar daripada semua tag `v*.*.*` lain. Build Gradle aplikasi membaca `android/key.properties` dan harus gagal, bukan memakai debug key, saat `REQUIRE_RELEASE_SIGNING=true`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `version` | string | `""` | Tag yang dirilis; kosong berarti tag yang di-push |
| `pre-release` | boolean | `false` | Tandai draft sebagai pre-release |
| `flutter-version` | string | wajib | Versi exact |
| `java-version` | string | `21` | |
| `working-directory` | string | `.` | Folder berisi `pubspec.yaml` |
| `app-name` | string | wajib | Awalan nama file APK |
| `app-title` | string | wajib | Awalan judul release |
| `package-name` | string | wajib | `applicationId` Android |
| `min-sdk` | number | wajib | `minSdkVersion` APK |
| `signer-cert-sha256` | string | wajib | SHA-256 publik sertifikat release, 64 hex kecil |
| `env-keys` | string | `""` | Key `.env` production dipisah spasi; kosong berarti tidak membundel `.env` |
| `test-env`, `test-library-url`, `test-library-sha256`, `test-library-path`, `fatal-infos` | | | Diteruskan ke `ci-flutter.yaml` |

Secret wajib: `KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_PASSWORD`, `KEY_ALIAS`. `DOTENV` wajib bila `env-keys` diisi dan ditolak bila kosong. Output: tidak ada. Permission: `contents: write`.

## delivery.yaml

Menerapkan delivery policy. Staging dan production hanya berjalan pada push ke `main`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `policy` | string | `ci-only` | `ci-only`, `manual`, atau `automatic` |
| `metadata` | string | wajib | Output `metadata` dari `container-release.yaml` |
| `records` | boolean | `false` | Tulis deployment record |
| `flash` | boolean | `false` | Langsung ke production; hanya dengan `automatic` |
| `release-evidence` | string | `attestation` | `attestation`, atau `github-run` untuk rilis `container-release-private.yaml`; `github-run` menolak `flash` |
| `application` | string | `""` | Slug; environment menjadi `<application>-staging`/`-production`, menggantikan `CD_APPLICATION` |
| `image-repository` | string | `""` | Menggantikan `CD_IMAGE_REPOSITORY` |
| `required-jobs` | string | `""` | JSON array pengganti `CD_REQUIRED_JOBS` |

`application`, `image-repository`, dan `required-jobs` wajib untuk `github-run` dan ditolak verifier untuk `attestation`.

Secret (semua opsional): `CD_SSH_KEY`, `CD_KNOWN_HOSTS`, `CD_APP_PRIVATE_KEY`. Output: tidak ada.

Permission: `contents: read`, `actions: read`, `attestations: read`, `id-token: write`.

## deploy.yaml

Memverifikasi rilis di runner, lalu mengirim satu request ke host lewat SSH. Berjalan hanya di `main`, pada event `push` atau `workflow_dispatch`, dalam environment bernama sama dengan `target`, atau `<application>-<target>` bila `application` diisi.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `operation` | string | wajib | `stage`, `promote`, `direct`, `rollback`, atau `status` |
| `target` | string | wajib | `staging` atau `production` |
| `metadata` | string | `""` | Wajib untuk `stage`, `promote`, `direct`; kosong untuk lainnya |
| `application`, `image-repository`, `required-jobs`, `release-evidence` | string | | Sama dengan [delivery.yaml](#deliveryyaml) |

Kombinasi yang diterima: `staging` dengan `stage`/`status`; `production` dengan `promote`/`direct`/`rollback`/`status`.

Secret wajib: `CD_SSH_KEY`, `CD_KNOWN_HOSTS`.

Output: `evidence`, JSON status terverifikasi dari host.

Variable: `CD_APPLICATION`, `CD_HOST`, `CD_PORT`, `CD_IMAGE_REPOSITORY`, `CD_REQUIRED_JOBS`, `CD_RELEASE_WORKFLOW_ID`, opsional `CD_TS_CLIENT_ID`, `CD_TS_AUDIENCE`, `CD_TS_HOST`.

Permission: `contents: read`, `actions: read`, `attestations: read`, `id-token: write`.

## rollback.yaml

Rollback production ke rilis terverifikasi sebelumnya. Hanya lewat `workflow_dispatch` di `main`.

Input: `application` (opsional, memakai environment `<application>-production`). Secret wajib: `CD_SSH_KEY`, `CD_KNOWN_HOSTS`. Output: `evidence`.

Permission: `contents: read`, `actions: read`, `attestations: read`, `id-token: write`.

## deployment-record.yaml

Membuka dan me-merge pull request di repository infrastruktur untuk memperbarui `deployments/<app>/<environment>.yaml`. Berjalan di environment `deployment-records`, hanya di `main` pada `push` atau `workflow_dispatch`.

| Input | Tipe | Default | Keterangan |
|---|---|---|---|
| `evidence` | string | wajib | Output `evidence` dari deploy atau rollback |
| `application` | string | `""` | Menggantikan `CD_APPLICATION` |
| `image-repository` | string | `""` | Menggantikan `CD_IMAGE_REPOSITORY` |
| `release-evidence` | string | `attestation` | Harus sama dengan yang dipakai saat deploy |

Secret wajib: `CD_APP_PRIVATE_KEY`. Output: tidak ada. Permission: `contents: read`.

Variable: `CD_APP_CLIENT_ID`, `CD_INFRA_OWNER`, `CD_INFRA_REPOSITORY`, `CD_BOT_LOGIN`, `CD_APPLICATION`, `CD_IMAGE_REPOSITORY`.
