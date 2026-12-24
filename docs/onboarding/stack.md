# Penyesuaian stack dan package manager

## Package manager Node.js

`ci-node.yaml` memilih toolchain melalui input `package-manager` (default `npm`) dan `package-manager-version`. Versi wajib exact `X.Y.Z` (bukan range atau `latest`) dan wajib diisi kecuali untuk npm. Node.js selalu dipasang karena script lint/test/build berjalan di Node.

| `package-manager` | Lockfile wajib | Install | Audit | Dependabot ecosystem |
|---|---|---|---|---|
| `npm` | `package-lock.json` | `npm ci` | `npm audit --audit-level=high` | `npm` |
| `bun` | `bun.lock` (`bun.lockb` ditolak) | `bun install --frozen-lockfile` | `bun audit --audit-level=high` | `bun` |
| `pnpm` | `pnpm-lock.yaml` | `pnpm install --frozen-lockfile` | `pnpm audit --audit-level high` | `npm` |
| `yarn` (4+) | `yarn.lock` | `yarn install --immutable` | `yarn npm audit --all --recursive --severity high` | `npm` |

Aplikasi wajib mendefinisikan script `lint`, `test` (bila `run-tests: true`) dan `build`; workflow memanggil `<package-manager> run <script>`. Yarn Classic (1.x) tidak didukung. Untuk Yarn, `nodeLinker: node-modules` di `.yarnrc.yml` adalah pola yang diuji regression; Plug'n'Play belum diuji di CI. Dependency graph GitHub belum membaca `bun.lock`, sehingga Dependabot alerts tidak melihat dependency transitif Bun; gate keamanan tetap `bun audit` dan Trivy di `source-security`. Status Dependabot untuk ecosystem lain belum diperiksa ulang pada revisi ini.

Dockerfile [A2](server.md#a22-dockerfile-dan-konfigurasi-build) memakai `npm ci`. Bila onboarding server memakai package manager lain, ganti juga install/build di stage frontend Dockerfile dengan command frozen yang sama.

## Penyesuaian stack

Gunakan satu caller utama [A3](server.md#a3-implementasi-ci) dan sesuaikan language jobs, `needs`, condition, aggregate results, exact required-job names, image build/health dan database contract. Jangan mengharuskan semua stack punya 12 atau 16 file. Template bukan pengganti test contract aplikasi.

| Kebutuhan | Referensi langsung | Penyesuaian |
|---|---|---|
| Go saja | [ci-go.yaml](../../.github/workflows/ci-go.yaml) | Hapus frontend job dan seluruh referensinya, sesuaikan Dockerfile |
| Node saja | [ci-node.yaml](../../.github/workflows/ci-node.yaml) | `package-manager` dan versinya (lihat [Package manager Node.js](#package-manager-nodejs)), working dir, tests, build |
| Java | [ci-java.yaml](../../.github/workflows/ci-java.yaml) | Java/Maven version dan Maven-aware source scan |
| PHP/Laravel | [ci-php.yaml](../../.github/workflows/ci-php.yaml), contoh [php-ci.yaml](../../examples/phase16/php-ci.yaml) | `composer.lock` wajib; script Composer `lint` dan `test` (atau matikan lewat `run-lint`/`run-tests`); `node-version` bila test butuh manifest Vite; `composer audit` juga gagal pada package yang sudah abandoned; health `/up`. Jalur server hanya SQLite atau tanpa database: migration Laravel di PostgreSQL belum didukung executor |
| DB/cache external | [compose.ci-smoke.yaml](https://github.com/Rizz404/portfolio-api/blob/a6335d031448707fcf7a2eec6778206cdb35eee2/compose.ci-smoke.yaml) | Disposable CI DB/cache, dummy credentials, `APP_IMAGE`, `pull_policy: never`, health dependency; gunakan reusable input smoke-compose-file sesuai kontrak |
| PostgreSQL/Flyway | [Portfolio deployment files](https://github.com/Rizz404/portfolio-api/tree/a6335d031448707fcf7a2eec6778206cdb35eee2) | `database: postgresql-flyway`, `database_service`, `dependency_services`, isolated DB, backup/schema gate; Flyway fingerprint bukan structural diff |
| PostgreSQL/goose | [inventory-api](https://github.com/Rizz404/inventory-api) | `database: postgresql-goose`, `database_service`, `dependency_services`, isolated DB, backup/schema gate |
| Tanpa database | [inventory-web](https://github.com/Rizz404/inventory-web) | `database: stateless`, hapus field SQLite, volume dan env DB |
| Internal metrics | [compose.monitoring.yaml](https://github.com/Rizz404/portfolio-api/blob/a6335d031448707fcf7a2eec6778206cdb35eee2/compose.monitoring.yaml) | Network/alias sesuai actual monitoring; overlay optional |
| Dependency review | [dependency-review.yaml](https://github.com/Rizz404/portfolio-api/blob/a6335d031448707fcf7a2eec6778206cdb35eee2/.github/workflows/dependency-review.yaml) | Cek entitlement dan dependency graph, bukan pengganti scan |

`compose.release.yaml` dibuat executor, bukan file template developer. `compose.identity.yaml` pada LRC khusus storage migration existing, bukan kewajiban app baru. Perubahan Compose di Git tidak otomatis disalin ke host pada image deploy; perubahan runtime contract memerlukan operator review, lifecycle lock, backup, effective config comparison dan target update. Jangan menyalin ports/networks/volumes/secrets/reference app identity. Untuk bahasa/database yang belum tersedia, buat reusable module/adapter dengan regression tests sebelum full CD; mulai CI-only bila perlu.
