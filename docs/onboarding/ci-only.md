# Onboarding: CI-only

Untuk agent: selesaikan dulu [Implementing CI/CD From This Repository](../../README.md#implementing-cicd-from-this-repository). Jangan mengubah apa pun sebelum pemilik menyetujui rencana.

Gunakan [A3](server.md#a3-implementasi-ci) untuk OCI release dengan policy `ci-only` dan `records: false`; berhenti setelah [A4](server.md#a4-pr-pertama-dan-image-release) lulus (bootstrap operator tidak diperlukan). Jika tidak membutuhkan OCI, gunakan [B1](paas.md#b1-ci-tanpa-container) tanpa deployment provider. Library, CLI, mobile app dan static artifact tidak harus menggunakan Docker. Untuk container build-only tanpa publication/attestation, gunakan kontrak [container-build.yaml](../../.github/workflows/container-build.yaml) yang sesuai; jangan berpura-pura memiliki release metadata. Reference CI-only: [platform-serverless-lab](https://github.com/Rizz404/platform-serverless-lab) (akses sesuai repository).

Expected protected PR/main validation, artifact bila perlu, tidak ada deploy credential atau accidental production trigger. Tidak perlu infra, SSH, records, DB adapter. Tambahkan deployment path kemudian jika dibutuhkan.
