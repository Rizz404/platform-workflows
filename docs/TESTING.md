# Pengujian

## Tes otomatis

Unit test Python, hanya standard library:

```sh
python3 -m unittest discover -s scripts/release -p 'test_*.py' -v
python3 -m unittest discover -s scripts/ci -p 'test_*.py' -v
python3 -m unittest discover -s scripts/mobile -p 'test_*.py' -v
```

Lint workflow dengan [actionlint](https://github.com/rhysd/actionlint):

```sh
go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.11
actionlint -ignore 'property "workflow_(repository|sha)" is not defined in object type'
```

Flag `-ignore` adalah workaround untuk issue actionlint yang dicatat di `validate.yaml`.

## CI

Berjalan pada setiap pull request dan push ke `main`, dan bisa dijalankan manual.

| Workflow | Yang diperiksa |
|---|---|
| `validate.yaml` | actionlint, unit test Python, `py_compile`, dan `bash -n` |
| `regression-languages.yaml` | `ci-node` (npm, Bun, pnpm, Yarn), `ci-java`, `ci-php`, `ci-dotnet` (dengan dan tanpa SQL Server), `ci-go` dengan race detector, audit NuGet yang harus gagal, dan parsing lockfile oleh Trivy |
| `regression-standalone.yaml` | `ci-go`, smoke test container standalone, build mode flash, dan image tanpa shell |
| `regression-flutter.yaml` | `ci-flutter`, unit test `scripts/mobile`, dan parsing `pubspec.lock` oleh Trivy |
| `regression-compose.yaml` | Smoke test container dengan dependency Compose |
| `regression-transient.yaml` | Audit dilewati saat registry mati, install tetap gagal, Trivy tanpa database, secret scan tetap gagal |
| `regression-skip.yaml` | Job bahasa yang di-skip tetap punya nama check, scan secret-only dan gate lulus (juga tanpa container), caller plan lama tetap start |

## Menambah bahasa atau package manager

Satu bahasa satu `ci-<language>.yaml`; package manager adalah input, bukan workflow terpisah. Setiap workflow `ci-*` harus:

1. Gagal pada package manager yang tidak didukung, lockfile hilang, atau format lockfile yang tidak bisa dibaca Trivy dan Dependabot.
2. Install dengan lockfile frozen.
3. Menjalankan lint atau format check, test, dan build.
4. Menjalankan audit dependency bawaan ekosistem. Pengecualian: Java dan Flutter, yang ditangani `source-security.yaml`.
5. Diakhiri `git diff --exit-code` pada seluruh working tree.
6. Mem-pin action ke commit SHA dan menjaga nama job tetap stabil.
7. Punya fixture di `tests/fixtures/` dan job di `regression-languages.yaml` (Flutter memakai `regression-flutter.yaml`). Format lockfile juga harus dicek di job `Lockfile Scan Regression`, karena Trivy exit 0 saat tidak bisa mem-parse lockfile.
8. Menambahkan nama manifest dan lockfile ke `DEPENDENCY_FILES` di `scripts/ci/plan.py` beserta test di `scripts/ci/test_plan.py`.

## Yang belum diuji

- Deployment end-to-end: repository ini tidak punya host uji, jadi `delivery`, `deploy`, `rollback`, dan `deployment-record` hanya diuji lewat unit test script dan lint.
- `image-scan.yaml` tidak punya regression job.
- `release-flutter.yaml` dan `container-release-private.yaml` tidak dijalankan oleh regression; yang diuji hanya script, isi workflow, dan `container-build.yaml` di bawahnya.
- Panduan setup server pada host baru, deployment PaaS, dan template Dockerfile aplikasi belum dijalankan end-to-end (catatan lama).
