# Operasi

Pemulihan rilis aplikasi dan pemeliharaan server deployment. Setup server ada di [DEPLOYMENT.md](DEPLOYMENT.md), perintah harian di [GUIDE.md](GUIDE.md#operasi-setelah-onboarding).

## Pemulihan

| Situasi | Tindakan |
|---|---|
| Perlu promosi production pada policy `manual` | Jalankan workflow *Deploy production* milik caller |
| Rilis production harus dibatalkan | Jalankan *Rollback production*; rilis terverifikasi sebelumnya dipulihkan bila kompatibilitas database mengizinkan |
| Deployment sukses tetapi record PR gagal | Verifikasi runtime, lalu jalankan *Synchronize deployment record* |

Sinkronisasi record membaca status terverifikasi dari host dan tidak membangun atau men-deploy ulang. Record PR di-merge dengan retry terbatas dan tidak melewati branch protection. Backup database tidak pernah di-restore otomatis; perubahan schema yang tidak kompatibel perlu maintenance oleh operator di host.

## Monitoring

Monitoring berada di repository terpisah. Cara menambah target ada di [DEPLOYMENT.md, bagian 10](DEPLOYMENT.md#10-monitoring-terpusat).

## Maintenance dan recovery server

- Patch OS/Docker/Compose secara terencana, review release compatibility, ambil backup off-host, dan uji restart/reboot pada lab atau maintenance window. Jangan global prune, jangan hapus DB/volume, jangan restart semua containers untuk satu update. Audit disk, image retention dan backup retention secara scoped; pertahankan previous verified images/evidence. Backup memuat env/credentials, enkripsi dan akses minimum; checksum bukan pengganti restore rehearsal.
- Rotasi operator key, per-app/env SSH key, registry pull credential, provider credentials. Tambahkan key baru dengan scope yang sama, uji sebelum revoke lama; update verified known_hosts bila ada host key rotation yang sah. Jangan trust host key berubah tanpa konfirmasi out-of-band.
- Upgrade executor hanya dari reviewed `platform-infra` revision melalui `install-cd.yaml` dengan registration lengkap host tersebut, test compatibility caller lama, no active/pending transaction, backup kode/permission dan state sebelum perubahan. Jangan menyalin `entry.py` baru saja tanpa module yang cocok. Workflow pin tidak membekukan server runtime. Jangan memasang executor sebelum platform-infra PR #107 (`1feae8e`) pada host yang staging-nya dimatikan otomatis: versi lama menolak release baru bila staging mati.
- Jika deployment gagal, periksa runner failed steps, `last-error.log`, pending marker, actual container/health, schema dan backup. Jangan edit pending/active manually untuk memaksa retry. Jika record gagal tetapi runtime sehat, gunakan `sync-deployment-record.yaml` (no redeploy). Rollback application hanya ketika previous evidence dan schema compatibility lulus; DB restore tetap operator-controlled.
- Jika host hilang, restore backup melalui runbook, provision replacement host, reconcile actual evidence dan record sequence sebelum enable delivery. Baseline bukan HA atau automated disaster recovery. Jangan copy private keys dari GitHub ke host. Perubahan hostname/host key/port harus diperbarui pada environment app yang terdampak, bukan semua repo.
