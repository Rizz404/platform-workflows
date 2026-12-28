# Onboarding: CI-only

Untuk agent: selesaikan dulu [Implementing CI/CD From This Repository](../../README.md#implementing-cicd-from-this-repository). Jangan mengubah apa pun sebelum pemilik menyetujui rencana.

Gunakan [A3](server.md#a3-implementasi-ci) untuk OCI release dengan policy `ci-only` dan `records: false`; berhenti setelah [A4](server.md#a4-pr-pertama-dan-image-release) lulus (bootstrap operator tidak diperlukan). Jika tidak membutuhkan OCI, gunakan [B1](paas.md#b1-ci-tanpa-container) tanpa deployment provider. Library, CLI, mobile app dan static artifact tidak harus menggunakan Docker. Untuk container build-only tanpa publication/attestation, gunakan kontrak [container-build.yaml](../../.github/workflows/container-build.yaml) yang sesuai; jangan berpura-pura memiliki release metadata. Reference CI-only: [platform-serverless-lab](https://github.com/Rizz404/platform-serverless-lab) (akses sesuai repository).

Self-hosted runner hanya untuk repository private; jangan pakai pada repository public karena pull request bisa menjalankan kode apa pun di mesin tersebut. Saat ini hanya [source-security.yaml](../../.github/workflows/source-security.yaml) yang menerima input `runner` (default `ubuntu-24.04`); job lokal memakai `runs-on` sendiri.

Expected protected PR/main validation, artifact bila perlu, tidak ada deploy credential atau accidental production trigger. Tidak perlu infra, SSH, records, DB adapter. Tambahkan deployment path kemudian jika dibutuhkan.
