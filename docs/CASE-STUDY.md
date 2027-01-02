# Studi kasus: Platform Workflows

## Ringkasan

Reusable GitHub Actions workflows yang memberi beberapa repository aplikasi satu pipeline yang sama, dari test sampai deployment dan rollback.

## Latar belakang

Aplikasi dengan stack berbeda (Go, Node.js, Java, PHP) butuh pemeriksaan dan cara rilis yang konsisten. Menyalin workflow ke setiap repository membuat perbaikan harus diulang di banyak tempat.

## Peranku

Solo developer: desain workflow, script Python dan Bash, test, regression fixture, dan dokumentasi.

## Tantangan dan solusi

### Record pull request yang tertinggal main

**Masalah:** deployment record dibuat lewat pull request terproteksi. Bila `main` repository infrastruktur berubah sementara checks berjalan, merge tertahan.

**Solusi:** script memantau status PR, melakukan rebase dengan `--force-with-lease`, dan merge hanya pada head yang diharapkan.

**Hasil:** kasus PR yang tertinggal ditangani tanpa melewati branch protection dan tanpa redeploy.

**Bukti:** `1d88daa`; `scripts/release/record.py`, `scripts/release/test_record.py`.

### Membedakan gangguan layanan dari temuan nyata

**Masalah:** registry audit atau mirror database yang tidak terjangkau terlihat sama dengan pemeriksaan yang gagal.

**Solusi:** wrapper yang membaca output: temuan dikenali lebih dulu, error jaringan diulang, sisanya diteruskan apa adanya.

**Hasil:** audit dilewati dengan warning saat layanan mati, sementara temuan tetap menggagalkan run.

**Bukti:** `64773c8`; `scripts/ci/transient.py`, `test_transient.py`, `regression-transient.yaml`.

### Melewati perubahan non-app tanpa melewatkan rilis gagal

**Masalah:** membandingkan hanya commit terakhir bisa men-skip rilis: perubahan aplikasi yang gagal dirilis diikuti perubahan dokumentasi akan terlihat sebagai non-app.

**Solusi:** classifier memeriksa setiap commit first-parent sejak run `main` terakhir yang job baseline-nya sukses, dan menjalankan semuanya bila ragu.

**Hasil:** nama required check tetap muncul dan perubahan yang belum dirilis tidak hilang.

**Bukti:** `e46bcef`; `scripts/ci/plan.py`, `test_plan.py`, `regression-skip.yaml`.

### Menjangkau host tanpa mengulang deployment

**Masalah:** koneksi SSH ke host perlu jalur privat dan tahan gangguan, tetapi request deployment tidak aman diulang.

**Solusi:** jalur tailnet dipilih lebih dulu dengan fallback ke alamat publik; retry hanya bila TCP tidak pernah terhubung.

**Hasil:** jalur ditentukan sebelum request dikirim.

**Bukti:** `447ee8c`, `4c5795c`, `64773c8`; `deploy.yaml`, `scripts/release/ssh-request.sh`.

## Hasil

Rilis bertag dari v0.1.0 sampai v0.14.1 (lihat [changelog](../CHANGELOG.md)), dengan unit test dan regression workflow di repository ini.

## Langkah berikutnya

Dukungan ekosistem lain (Python, Flutter/Dart, Java Gradle, .NET) saat ada repository yang membutuhkan.
