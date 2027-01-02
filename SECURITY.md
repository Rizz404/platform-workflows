# Security

## Versi yang didukung

Hanya rilis stabil terbaru. Perbaikan tidak di-backport; caller perlu memperbarui pin commit SHA.

## Melaporkan celah keamanan

Laporkan secara privat lewat tab **Security** repository ini, menu **Report a vulnerability**. Jangan membuka issue publik untuk celah keamanan.

Sertakan workflow yang terdampak, commit SHA yang dipakai, langkah reproduksi, dan dampaknya. Jangan sertakan secret, private key, atau host asli.

## Yang bisa diharapkan

Ini project solo developer tanpa SLA. Laporan dibaca dan ditindaklanjuti sesuai tingkat keparahannya.

## Catatan untuk pemakai

- Pin setiap `uses:` ke commit SHA yang sudah direview.
- Self-hosted runner hanya untuk repository private.
- `release-evidence: github-run` tidak memakai tanda tangan, sehingga lebih lemah daripada artifact attestation. Tidak ada bukti kriptografis yang mengikat digest ke run, jadi kepercayaan bertumpu pada data GitHub API dan pada siapa pun yang bisa mengubah workflow di `main`.
- Secret keystore dan `DOTENV` pada rilis Android hanya diberikan ke caller yang di-pin ke SHA yang sudah direview. Isi `.env` yang dibundel bisa diekstrak dari APK, jadi jangan berisi secret server.
- Secret bersyarat di caller bukan batas keamanan terhadap contributor yang bisa mengubah workflow di repository yang sama.
