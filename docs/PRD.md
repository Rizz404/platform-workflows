# Product Requirements Document

## Status fitur

| ID | Fitur | Prioritas | Status | Selesai | Catatan |
|---|---|---|---|---|---|
| F1 | CI per bahasa | Wajib | Selesai | 2026-12-24 | Go, Node.js, Java, PHP |
| F2 | Security scan | Wajib | Selesai | 2026-12-03 | |
| F3 | Container build dan smoke test | Wajib | Selesai | 2026-11-29 | `linux/amd64` |
| F4 | Attestation dan release metadata | Wajib | Selesai | 2026-12-02 | Hanya Docker Hub |
| F5 | Klasifikasi perubahan dan required gate | Wajib | Selesai | 2026-12-24 | |
| F6 | Delivery, rollback, deployment record | Wajib | Selesai | 2026-12-03 | Runtime host ada di `platform-infra` |
| F7 | Toleransi gangguan layanan | Sebaiknya | Selesai | 2026-12-24 | |
| F8 | Flash release | Opsional | Selesai | 2026-12-29 | Belum ada contoh caller |
| F9 | Python, Flutter/Dart, Java Gradle, .NET | Opsional | Rencana | | Satu per rilis saat ada repository yang butuh |

## Masalah

Setiap repository aplikasi menulis pipeline sendiri sehingga pemeriksaan, cara rilis, dan cara rollback berbeda-beda dan sulit diperbarui.

## Target pengguna

Solo developer pemilik beberapa aplikasi dengan stack berbeda yang di-deploy ke server sendiri atau PaaS.

## Tujuan

- Satu sumber pipeline yang dipakai lewat pin commit SHA.
- Rilis ke production hanya dari artifact yang sudah diverifikasi.
- Pemeriksaan yang gagal atau tidak pasti tidak dianggap lulus.

## Kebutuhan non-fungsional

- Action pihak ketiga dipin ke commit SHA.
- Script tanpa dependency di luar standard library Python.
- Caller lama tetap bisa start saat workflow mendapat fitur baru.

## Di luar cakupan

- Kode, test, Dockerfile, dan konfigurasi runtime aplikasi.
- Provisioning server (ada di `platform-infra`).
- Restore database otomatis.
- Adapter deployment PaaS generik.

## Kriteria keberhasilan

Merge ke `main` pada aplikasi dengan `policy: automatic` sampai ke production tanpa input manual, dan setiap rilis bisa ditelusuri ke commit, digest, dan run-nya.

## Pemeriksaan terbuka

- Onboarding server greenfield dan setup host kedua belum dijalankan end-to-end (catatan lama).
- Flash release tidak bisa diverifikasi penuh tanpa runtime host.

## Detail fitur

### F1. CI per bahasa
- **Masalah:** perintah install, test, dan audit berbeda di tiap repository.
- **Hasil:** empat workflow dengan lockfile frozen, audit, dan cek working tree.
- **Batasan:** Yarn Classic tidak didukung; dependency pnpm, Yarn, dan Composer tidak di-cache.
- **Bukti:** `61e6303`, `c35489f`, `4fec514`, `642e0bd`; `.github/workflows/ci-*.yaml`, `regression-languages.yaml`.

### F2. Security scan
- **Masalah:** secret atau dependency rentan bisa ikut ter-merge.
- **Hasil:** Trivy secret scan dan dependency scan HIGH/CRITICAL, bisa di self-hosted runner.
- **Batasan:** dependency scan dilewati bila tidak ada database sama sekali.
- **Bukti:** `9aa62bd`, `21b521e`, `6822755`; `source-security.yaml`.

### F3. Container build dan smoke test
- **Masalah:** image yang lolos build belum tentu bisa start.
- **Hasil:** build, scan, SBOM, smoke test non-root, publish opsional, kompilasi Go di runner.
- **Batasan:** hanya `linux/amd64`.
- **Bukti:** `25892e3`, `d0b6cbf`, `462f9de`; `container-build.yaml`, `regression-compose.yaml`.

### F4. Attestation dan release metadata
- **Masalah:** deployment perlu bukti bahwa image berasal dari commit dan run tertentu.
- **Hasil:** signed provenance dan metadata JSON.
- **Batasan:** `image-name` harus `docker.io/...`; butuh entitlement artifact attestation.
- **Bukti:** `b199081`, `ef9f028`; `container-release.yaml`, `scripts/release/test_release.py`.

### F5. Klasifikasi perubahan dan required gate
- **Masalah:** perubahan dokumentasi menjalankan dan men-deploy semuanya.
- **Hasil:** perubahan non-app melewati test, container, dan delivery; gate tetap muncul.
- **Batasan:** default mati (`force-full: true`).
- **Bukti:** `9aa62bd`, `e46bcef`; `scripts/ci/plan.py`, `test_plan.py`, `test_gate.py`.

### F6. Delivery, rollback, deployment record
- **Masalah:** deploy manual sulit diulang dan tidak tercatat.
- **Hasil:** tiga delivery policy, verifikasi rilis, rollback, record lewat pull request.
- **Batasan:** butuh `platform-infra`; tidak ada restore database otomatis.
- **Bukti:** `9aa62bd`, `1d88daa`, `447ee8c`, `4c5795c`; `delivery.yaml`, `scripts/release/`.

### F7. Toleransi gangguan layanan
- **Masalah:** registry atau mirror yang down menggagalkan run tanpa ada temuan.
- **Hasil:** retry, lalu audit dilewati dengan warning; install dan attestation tetap gagal.
- **Batasan:** deteksi berdasarkan pola teks error.
- **Bukti:** `64773c8`; `scripts/ci/transient.py`, `regression-transient.yaml`.

### F8. Flash release
- **Masalah:** perbaikan mendesak tertahan pemeriksaan yang lama.
- **Hasil:** opt-in lewat label PR, langsung ke production, image scan menyusul.
- **Batasan:** butuh `direct_enabled` di host; production bisa down selama pemulihan.
- **Bukti:** `4427f26`, `b31ff86`; `image-scan.yaml`, `plan.py`.
