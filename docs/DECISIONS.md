# Keputusan teknis

Alasan yang tidak tercatat di repository ditulis belakangan berdasarkan desain, dan ditandai begitu.

## D01. Reusable workflows dengan pin commit SHA
- Tanggal: 2026-11-27
- Status: Diterima

**Konteks:** beberapa repository aplikasi butuh pipeline yang sama.

**Pilihan:** menyalin workflow ke tiap repository, atau memanggil satu sumber lewat `workflow_call`.

**Keputusan:** satu repository reusable workflows; caller memakai commit SHA dari tag rilis.

**Alasan:** ditulis belakangan dari desain: perbaikan cukup di satu tempat, dan SHA tidak bisa berubah seperti tag atau branch.

**Konsekuensi:** caller tidak berubah tanpa sengaja, tetapi setiap upgrade perlu memperbarui pin di semua caller.

**Bukti:** `61e6303`; `examples/phase16/`.

## D02. Rilis diverifikasi di runner, tanpa menjalankan source caller
- Tanggal: 2026-12-03
- Status: Diterima

**Konteks:** job deployment memegang SSH key.

**Pilihan:** percaya pada output job sebelumnya, atau memverifikasi ulang run, artifact, dan provenance.

**Keputusan:** deploy hanya image dengan digest yang lolos `verify.py`; script diambil dari `job.workflow_sha`.

**Alasan:** ditulis belakangan dari desain: kredensial deployment tidak boleh terpapar kode dari repository aplikasi.

**Konsekuensi:** rilis bisa ditelusuri; repository public wajib memakai artifact attestation.

**Pembaruan 2027-01-02:** repository private tanpa attestation bisa memakai `release-evidence: github-run`, yang lebih lemah karena tidak bertanda tangan. Workflow-nya dipisah dari `container-release.yaml` karena, menurut komentar di file, `packages: write` di sana akan membuat caller lama gagal start.

**Bukti:** `b199081`, `ef9f028`, `9aa62bd`, `3064622`; `scripts/release/verify.py`, `container-release-private.yaml`.

## D03. Deployment lewat SSH request terbatas yang tidak diulang setelah terhubung
- Tanggal: 2026-12-24
- Status: Diterima

**Konteks:** host bisa sesaat tidak terjangkau, tetapi mengulang request yang sudah diterima bisa menjalankan deployment dua kali.

**Pilihan:** retry semua kegagalan SSH, tidak retry, atau retry hanya sebelum koneksi TCP terbentuk.

**Keputusan:** host menerima satu request lewat forced command; retry hanya bila koneksi tidak pernah terbentuk.

**Alasan:** tercatat di komentar `ssh-request.sh` dan `deploy.yaml`: setelah terhubung, host mungkin sedang mengerjakan request.

**Konsekuensi:** tidak ada deployment ganda; koneksi yang putus di tengah perlu rekonsiliasi manual.

**Bukti:** `9aa62bd`, `64773c8`; `scripts/release/ssh-request.sh`.

## D04. Deployment record lewat pull request terproteksi
- Tanggal: 2026-12-03
- Status: Diterima

**Konteks:** repository infrastruktur perlu mencatat apa yang sedang berjalan.

**Pilihan:** push langsung ke `main`, atau pull request dengan checks.

**Keputusan:** GitHub App membuka PR, menunggu checks, lalu squash merge tanpa bypass; record yang gagal disinkronkan ulang tanpa redeploy.

**Alasan:** ditulis belakangan dari desain: branch protection tetap berlaku untuk bot.

**Konsekuensi:** riwayat deployment bisa diaudit; PR bisa tertinggal `main` dan perlu rebase dengan retry.

**Bukti:** `9aa62bd`, `1d88daa`; `scripts/release/record.py`.

## D05. Fail-closed: satu gate dan classifier konservatif
- Tanggal: 2026-12-24
- Status: Diterima

**Konteks:** job yang di-skip lewat `if` atau `paths` membuat required check hilang atau pending.

**Pilihan:** trigger `paths`, `if` per job, atau skip di dalam reusable workflow dengan satu gate.

**Keputusan:** nama check tetap; hanya `app-changed=false` yang diizinkan melewati test; keraguan berarti jalankan semua.

**Alasan:** tercatat di komentar `plan.py` dan dokumentasi sebelumnya.

**Konsekuensi:** aman secara default, tetapi penghematan baru ada setelah caller mengisi `non-app-paths`.

**Bukti:** `9aa62bd`, `e46bcef`; `ci-gate.yaml`, `scripts/ci/plan.py`.

## D06. Gangguan layanan boleh melewati audit, tidak boleh melewati attestation
- Tanggal: 2026-12-24
- Status: Diterima

**Konteks:** audit bergantung pada layanan pihak ketiga.

**Pilihan:** gagalkan run, abaikan semua error, atau bedakan gangguan dari temuan.

**Keputusan:** audit dan scan dilewati dengan warning hanya untuk error jaringan; install, push, dan attestation tetap gagal.

**Alasan:** tercatat di komentar `transient.py` dan `container-release.yaml`.

**Konsekuensi:** run tidak tertahan gangguan, tetapi run hijau bisa berarti ada pemeriksaan yang tidak berjalan.

**Bukti:** `64773c8`; `scripts/ci/transient.py`.

## D07. Flash release opt-in dengan jalur normal sebagai fallback
- Tanggal: 2026-12-29
- Status: Diterima

**Konteks:** perbaikan mendesak butuh waktu rilis lebih pendek.

**Pilihan:** mematikan pemeriksaan secara manual, atau jalur khusus yang dibatasi.

**Keputusan:** jalur `direct` yang mati secara default, dipicu label PR, ditolak untuk migration atau schema dan saat ada rilis yang tertinggal.

**Alasan:** tercatat di komentar `plan.py`: perubahan schema tidak bisa dibatalkan dengan mengembalikan image lama.

**Konsekuensi:** lebih cepat, tetapi production bisa down sampai image lama dipulihkan.

**Bukti:** `4427f26`; `delivery.yaml`, `scripts/ci/plan.py`.
