# Setup server untuk shared CI/CD

Untuk agent: selesaikan dulu [Implementing CI/CD From This Repository](../README.md#implementing-cicd-from-this-repository). Jangan mengubah apa pun sebelum pemilik menyetujui rencana.

Dokumen ini menyiapkan host Linux baru atau existing agar dapat menjadi target deployment platform yang sudah kita bangun. Tidak perlu Plesk. Setelah setup, gunakan [Onboarding server](onboarding/server.md) untuk setiap aplikasi. Ini bukan tutorial membangun ulang platform atau memasang semua tools pada setiap host.

**Status:** kontrak installer dan executor berasal dari source referensi implementasi serta acceptance satu host AlmaLinux existing. Instalasi pada host kedua Ubuntu/Debian/AlmaLinux/Rocky belum dijalankan end-to-end. Command paket dipertahankan dari panduan sebelumnya; periksa dokumentasi resmi dan versi saat digunakan. Nama host, IP, port, operator, app slug dan domain di bawah adalah contoh; ganti dengan nilai aktual. Jangan jalankan di server existing tanpa audit. Seluruh perintah CLI satu baris; isi file dan script boleh multiline.

## 1. Kapan memakai dokumen ini?

| Kondisi | Tindakan |
|---|---|
| Host sudah memiliki shared executor, permissions dan acceptance | Langsung [Onboarding server](onboarding/server.md) |
| Host Linux belum mempunyai shared infrastructure | Ikuti dokumen ini |
| PaaS (Vercel, dll.) | [Onboarding PaaS](onboarding/paas.md); tidak perlu host ini |
| CI-only | [Onboarding CI-only](onboarding/ci-only.md); tidak perlu host ini |
| Host rootless Podman, Kubernetes, Windows atau non-container | Perlu adapter lain; jangan menganggap installer ini kompatibel |

Plesk hanyalah control panel/reverse proxy yang dipakai salah satu host. Runtime saat ini menggunakan rootful Docker Engine dengan Compose plugin, SSH, Python stdlib, local state, root-owned config, dan sudo exact argv. Local dev menggunakan rootless Podman; jangan mengganti `docker` menjadi `podman` pada executor secara mekanis. Staging dan production **untuk satu aplikasi** berada pada host sama, karena promotion membaca staged evidence dan lock lokal. Aplikasi berbeda boleh berada di host berbeda setelah host acceptance, dengan slug unik dan registration per host.

## 2. Peta repo dan file

```mermaid
flowchart TD
    A[Operator workstation] --> B[platform-infra inventory and host registration]
    B --> C[Protected infra PR]
    C --> D[playbooks/install-cd.yaml via Ansible]
    E[roles/deployment_transaction/files entry transaction release] --> D
    D --> F[Target /opt/platform-cd/bin]
    D --> G[platform-cd account and scoped sudoers]
    H[Operator app provisioning] --> I[Trusted config JSON and baseline Compose]
    F --> J[Host acceptance]
    G --> J
    I --> J
    J --> K[Onboarding server]
    K --> L[platform-workflows deploy.yaml and verify.py]
    L --> M[Restricted SSH to entry.py]
    M --> N[transaction.py and Compose]
    N --> O[State and backup evidence]
    O --> P[Protected infra deployment record PR]
    N --> Q[Centralized monitoring]
```

| Lokasi | File / konfigurasi | Tindakan |
|---|---|---|
| `platform-infra` | `ansible.cfg`, `requirements.yaml` | Reuse; review runtime control node |
| `platform-infra` | `inventories/hosts/vps-01/hosts.yaml` | Contoh konvensi baru, buat untuk host baru; jangan overwrite inventory existing |
| `platform-infra` | `deployments/hosts/vps-01.yaml` | Contoh konvensi baru, daftar lengkap app slug pada host ini |
| `platform-infra` | `playbooks/install-cd.yaml` | Reuse setelah source review; tidak memasang OS packages |
| `platform-infra` | `roles/deployment_transaction/files/{entry,transaction,release,idle,export_status}.py` | Source runtime yang disalin installer |
| `platform-infra` | `playbooks/onboard.yaml`, `roles/application_layout/` | Opsional provisioning layout jika contract/inventory cocok; bukan greenfield app deployment otomatis |
| Server | `/opt/platform-cd/bin/{entry,transaction,release,idle}.py` | Root-owned executor dan pembersih staging |
| Server | `/etc/systemd/system/platform-cd-idle.{service,timer}` | Mematikan staging menganggur, dipasang installer |
| Server | `/etc/systemd/system/platform-cd-status.{service,timer}` | Menulis `/var/lib/platform-status/status.json` setiap menit, dipasang installer |
| Server | `/opt/platform-cd/config/<app>/{staging,production}.json` | Trusted per-app config, dibuat saat onboarding server |
| Server | `/var/lib/platform-cd/<app>/<env>/` dan `lifecycle.lock` | Evidence/lock generated runtime; bukan file yang dibuat manual |
| Server | `/var/lib/platform-cd-user/.ssh/authorized_keys` | Root-owned, append restricted key per app/env |
| Server | `/etc/sudoers.d/platform-cd` | Generated exact permission list, per host |
| Server | `/var/backups/<app>/` | Backup runtime, root-only; data sensitif |
| Repo aplikasi | `.github/workflows/ci.yaml`, `Dockerfile`, `compose.ci-smoke.yaml`, env contract | Onboarding server setelah setup |
| Repo aplikasi | `deploy-production.yaml`, `rollback-production.yaml`, `sync-deployment-record.yaml` di `.github/workflows/` | Thin operational callers |
| `platform-workflows` | `.github/workflows/deploy.yaml`, `scripts/release/verify.py`, `delivery.yaml`, `deployment-record.yaml`, `scripts/release/record.py` | Runner verification, deployment, records; pin versi existing |
| `platform-infra` | `deployments/<app>/{staging,production}.yaml`, `.github/workflows/record-guard.yaml`, `scripts/record-guard.py` | Record base/guard; jangan edit record hasil bot manual |
| `centralized-monitoring-deployment` | `prometheus/targets/https.json`, `prometheus/prometheus.yml` | Actual targets; host cross-network perlu secure connectivity |
| `centralized-monitoring` | `compose.yaml`, `prometheus/`, `grafana/` | Template stack; tidak wajib install duplikat di host baru |

Nama inventory/registration baru di atas adalah **usulan konvensi file**, bukan file yang sudah ada. Installer existing memakai `hosts: all` dan menuntut tepat satu host serta list app nonempty. Inventory dan file vars khusus host cukup untuk menjalankannya tanpa perubahan source bila host compatible. Validasi workflow infra mungkin memiliki schema/path allowlist; review dan update secara minimal bila new path belum diterima, jangan bypass.

## 3. Prasyarat host dan pilihan OS

| Komponen | Kebutuhan |
|---|---|
| OS | Linux maintained; contoh Ubuntu 24.04 LTS, Debian 13, AlmaLinux 9, Rocky Linux 9 |
| Arsitektur | Image harus tersedia untuk CPU host (amd64/arm64); jangan asumsi image amd64 otomatis bekerja pada arm64 |
| OS privileges | Operator SSH key dan sudo/root yang disetujui; automation account berbeda |
| Container | Docker rootful, Compose plugin mendukung `config --format json`, `up --wait`, `--wait-timeout`, `--pull never`, `--no-build`, `--no-deps` |
| Python | `/usr/bin/python3` + `sqlite3`, `fcntl`, stdlib; baseline executor teruji Python 3.9; Ansible managed-node Python minimum bergantung versi core |
| Network | Registry pull, outbound HTTPS/DNS, inbound SSH dari CI path yang diizinkan; HTTP/HTTPS hanya untuk public proxy |
| Storage | Cukup untuk image layers, dua env, DB, logs, backups dan recovery image; capacity plan sesuai beban |
| Recovery | Provider console/rescue access, backup off-host, recovery operator |

Untuk contoh satu aplikasi ringan, 2 vCPU/4 GiB RAM dapat menjadi titik awal evaluasi, bukan minimum yang dijamin. Java, PostgreSQL/Redis, LibreTranslate, monitoring, beberapa environment dan concurrent builds memerlukan sizing berdasarkan metrics. Staging+production tidak boleh berbagi persistent DB/volume. Jangan install registry, Kubernetes, Backstage, monitoring stack, Ansible atau gh di target hanya karena platform mengenalnya.

**Terminal:** SSH host target / Bash (default contoh Linux baru; jika Zsh tetap gunakan command compatible) | tidak ada repo | cwd bebas. Login melalui provider console untuk initial setup dan verifikasi host key.

```bash
cat /etc/os-release
uname -m
uname -r
free -h
df -hT
lsblk
ip -br addr
ss -lntup
systemctl --failed
```

Untuk server existing: `docker version`, `docker compose version`, `docker ps`, `docker network ls`, `docker volume ls`, `getent passwd platform-cd`, `ls -ld /opt/platform-cd /var/lib/platform-cd`, `visudo -c` (sebagai root) bila komponen tersedia. Periksa paket konfliktual, control panel, reverse proxy dan firewall existing. Jangan remove Podman/runc, ganti firewall, menghapus volumes atau restart daemon pada host berisi workload tanpa migration plan. Jika shared runtime sudah ada, audit dulu dan pindah ke onboarding server; jangan overwrite state.

## 4. Initial OS, operator SSH dan security

### 4.1 Paket dasar

**SSH host baru / Bash / operator sudo | cwd bebas.** Pilih satu keluarga OS. Upgrade paket pada fresh host; bila reboot dibutuhkan gunakan maintenance window dan provider console.

Ubuntu/Debian:

```bash
sudo apt update
sudo apt upgrade
sudo apt install python3 openssh-server sudo curl ca-certificates git
sudo systemctl enable --now ssh
```

AlmaLinux/Rocky:

```bash
sudo dnf upgrade
sudo dnf install python3 openssh-server sudo curl ca-certificates git
sudo systemctl enable --now sshd
```

`git` di server opsional (tidak dipakai oleh executor); boleh omit jika tidak dibutuhkan. Ansible dan gh tetap di WSL. Jangan upgrade Python system dengan pip global; managed node compatibility perlu diperiksa terhadap Ansible control node.

### 4.2 Operator key dan host key verification

**Workstation | WSL / Fish | cwd bebas.** Gunakan key operator khusus (passphrase direkomendasikan); jangan pakai deployment key GitHub untuk login operator.

```fish
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -C vps-01-operator -f ~/.ssh/vps-01-operator
```

Jika key sudah ada, jangan overwrite. Pada provider console (root), cek fingerprint server yang benar:

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

**WSL Fish:** ambil key host dan bandingkan fingerprint dengan provider console sebelum mempercayainya. Ganti `203.0.113.10` (alamat dokumentasi, bukan IP real).

```fish
ssh-keyscan -t ed25519 -p 22 203.0.113.10 > ~/.ssh/vps-01.known_hosts
ssh-keygen -lf ~/.ssh/vps-01.known_hosts
```

Jika fingerprint cocok, masukkan public host key terverifikasi ke known_hosts standar atau tetapkan file khusus di SSH config. Contoh `~/.ssh/config` (tambahkan, jangan overwrite entry existing):

```sshconfig
Host vps-01
    HostName 203.0.113.10
    Port 22
    User operator
    IdentityFile ~/.ssh/vps-01-operator
    IdentitiesOnly yes
    UserKnownHostsFile ~/.ssh/vps-01.known_hosts
    StrictHostKeyChecking yes
```

Buat user operator melalui provider console, apabila belum ada (Ubuntu/Debian group `sudo`; AlmaLinux/Rocky group `wheel`):

```bash
sudo useradd -m -s /bin/bash operator
sudo passwd operator
```

```bash
sudo usermod -aG sudo operator
```

Untuk RPM, ganti command terakhir dengan `sudo usermod -aG wheel operator`. Gunakan password kuat untuk sudo bila dibutuhkan, jangan gunakan password sebagai akses SSH rutin. Tambahkan **public** key operator ke `/home/operator/.ssh/authorized_keys` melalui console dengan owner operator, dir 0700, file 0600; jangan copy private key. Contoh pada fresh account:

```bash
sudo install -d -o operator -g operator -m 0700 /home/operator/.ssh
sudo install -o operator -g operator -m 0600 /dev/null /home/operator/.ssh/authorized_keys
sudoedit /home/operator/.ssh/authorized_keys
```

Command `install /dev/null` hanya jika file belum ada; bila existing, append key yang sudah direview tanpa truncate. Paste isi `vps-01-operator.pub` yang dibuat workstation. Pada SELinux host perbaiki context jika diperlukan: `sudo restorecon -RFv /home/operator/.ssh`. Uji sesi SSH kedua dari WSL, biarkan provider console terbuka:

```fish
ssh vps-01
```

**SSH host / Bash:** `sudo -v`, `sudo id -u` harus berhasil (output 0). Baru setelah key login dan sudo berhasil, pertimbangkan hardening OpenSSH. Periksa seluruh effective config (`sshd -T`, `sshd -T -C user=operator,host=vps-01,addr=ACTUAL_CLIENT_IP` dengan nilai nyata). Nonaktifkan password/keyboard-interactive dan root SSH login hanya jika tidak memutus operator, provisioner lain atau rescue; jangan mengubah global sshd pada existing shared host tanpa approval. Contoh fresh host drop-in `/etc/ssh/sshd_config.d/00-platform-hardening.conf` (cek precedence):

```sshconfig
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
```

```bash
sudo sshd -t
sudo sshd -T | grep -E '^(pubkeyauthentication|passwordauthentication|kbdinteractiveauthentication|permitrootlogin) '
```

Reload service yang benar (`sudo systemctl reload ssh` Debian family, `sudo systemctl reload sshd` RPM family), uji sesi baru sebelum tutup sesi lama. Jika gagal, rollback drop-in dari console. `platform-cd` nanti memakai forced SSH keys, bukan shell operator. Periksa `AllowUsers`/`Match` existing agar account restricted dapat bekerja tanpa melonggarkan policy host.

### 4.3 Firewall dan exposure

Gunakan provider firewall + host firewall sesuai platform. Izinkan SSH hanya dari operator dan jalur runner yang benar. GitHub-hosted runners mempunyai alamat egress yang berubah; jangan memblokir semua akses CI lalu memperbaikinya dengan menonaktifkan firewall. Jika perlu fixed allowlist gunakan trusted runner/network yang sesuai policy. Jangan expose Docker socket TCP, database, metrics, staging port, atau dashboard admin ke internet. Publikasikan service aplikasi ke `127.0.0.1:HOST_PORT:CONTAINER_PORT`; proxy yang membuka 80/443.

Fresh Ubuntu/Debian, jika memilih UFW (jangan aktifkan bersama firewall manager lain):

```bash
sudo apt install ufw
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status verbose
```

Ganti port SSH sebelum enable. Rule SSH di atas broad untuk contoh awal; perketat sesuai ingress operator/runner, gunakan provider firewall. 80/443 hanya bila akan ada public reverse proxy. Fresh AlmaLinux/Rocky dengan firewalld:

```bash
sudo dnf install firewalld
sudo systemctl enable --now firewalld
sudo firewall-cmd --get-active-zones
sudo firewall-cmd --list-all
```

Pilih zone interface aktual; contoh zone `public` bila memang active:

```bash
sudo firewall-cmd --zone=public --permanent --add-service=ssh
sudo firewall-cmd --zone=public --permanent --add-service=http
sudo firewall-cmd --zone=public --permanent --add-service=https
sudo firewall-cmd --reload
sudo firewall-cmd --zone=public --list-all
```

Jika nonstandard SSH port, izinkan port aktual dahulu. Uji ingress dari workstation/provider console setelah perubahan. Docker membuat aturan packet filtering sendiri; published port bisa melewati UFW. Jangan mematikan iptables/nftables Docker. Bind loopback dan uji exposure dari luar host (IPv4/IPv6), bukan hanya membaca status firewall. Referensi [Docker packet filtering](https://docs.docker.com/engine/network/packet-filtering-firewalls/) dan [port publishing](https://docs.docker.com/engine/network/port-publishing/).

## 5. Instalasi Docker Engine dan Compose

Jalankan pada fresh Linux target yang sudah dipilih. Jika Docker existing dan healthy, lewati instalasi, cukup audit versi/capabilities. Jika paket distro konflik dengan Docker CE, lakukan resolusi sesuai official OS guide setelah memastikan tidak ada workload; jangan melakukan removal massal. Control panel (Plesk) memiliki package/lifecycle sendiri, ikuti prosedur panel. Jangan menggunakan `curl | sh` untuk production.

### 5.1 Ubuntu / Debian

**SSH host baru / Bash / operator sudo | cwd bebas.** Pilih distribusi berdasarkan `/etc/os-release`. Berikut menggunakan variabel `ID` dan codename resmi; hanya untuk Ubuntu/Debian asli yang supported.

```bash
sudo apt update
sudo apt install ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
. /etc/os-release
printf '%s %s\n' "$ID" "$VERSION_CODENAME"
```

Pastikan output `ubuntu` atau `debian`, codename nonempty, release supported. Jalankan hanya setelah itu:

```bash
sudo curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
printf 'Types: deb\nURIs: https://download.docker.com/linux/%s\nSuites: %s\nComponents: stable\nArchitectures: %s\nSigned-By: /etc/apt/keyrings/docker.asc\n' "$ID" "${UBUNTU_CODENAME:-$VERSION_CODENAME}" "$(dpkg --print-architecture)" | sudo tee /etc/apt/sources.list.d/docker.sources
sudo apt update
apt-cache policy docker-ce docker-compose-plugin
sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

Review candidate version dan sumber sebelum install. Untuk pinned OS package versions, pilih dari repository aktual sesuai maintenance policy; jangan menebak versi terbaru. Source: [Docker Ubuntu](https://docs.docker.com/engine/install/ubuntu/), [Docker Debian](https://docs.docker.com/engine/install/debian/).

### 5.2 AlmaLinux / Rocky Linux

**SSH host baru / Bash / operator sudo | cwd bebas.** Pilih salah satu repo yang sesuai OS.

```bash
sudo dnf install dnf-plugins-core
```

AlmaLinux:

```bash
sudo dnf config-manager --add-repo https://download.docker.com/linux/alma/docker-ce.repo
```

Rocky Linux:

```bash
sudo dnf config-manager --add-repo https://download.docker.com/linux/rocky/docker-ce.repo
```

Keduanya:

```bash
sudo dnf list docker-ce --showduplicates
sudo dnf install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
```

Saat RPM meminta trust key, bandingkan fingerprint dengan official guide (saat diperiksa: `060A 61C5 1B55 8A7F 742B 77AA C52F EB6B 621E 9F35`). Jangan disable SELinux; audit bind mount labels dan permissions per aplikasi. Referensi [Docker AlmaLinux](https://docs.docker.com/engine/install/almalinux/), [Docker Rocky Linux](https://docs.docker.com/engine/install/rockylinux/).

### 5.3 Acceptance runtime host

**SSH host / Bash / sudo | cwd bebas.**

```bash
sudo docker version
sudo docker compose version
sudo docker info --format '{{.OSType}} {{.Architecture}} {{.CgroupVersion}} {{.CgroupDriver}} {{json .SecurityOptions}}'
sudo docker run --rm hello-world
sudo docker compose up --help
sudo docker compose config --help
python3 -c 'import sqlite3,fcntl,hashlib,urllib.request; print(sqlite3.sqlite_version)'
command -v docker
command -v sha256sum
```

Hello-world adalah test resmi disposable, bukan deployment release; tag test bukan pin produksi. Periksa `--wait`, `--wait-timeout`, `--pull`, `--no-deps`, `--no-build`, config JSON. Rootful Docker default harus sesuai executor: jangan memakai rootless context atau userns-remap tanpa acceptance khusus. Cek memory/CPU/PID cgroup capabilities dan service resources. Tidak perlu memberi `platform-cd` membership group `docker`; akses socket setara akses root. Operator dapat menggunakan sudo. Jangan expose daemon remote TCP. Referensi [Compose plugin](https://docs.docker.com/compose/install/linux/).

## 6. Registrasi server di platform-infra

### 6.1 Control node Ansible

**WSL / Fish | repo `platform-infra` | `main` | root repo.** Gunakan native `gh`, bukan `gh.exe`. Jika belum clone, clone private repo melalui autentikasi operator; jangan clone ke host target. Gunakan dependency repo, bukan versi terbaru sembarang.

```fish
ansible --version
ansible-playbook --version
ansible-galaxy collection install -r requirements.yaml
```

Jika Ansible belum terpasang, contoh `sudo dnf install ansible-core`; cek versi Python target yang didukung release tersebut. Baseline control node ansible-core 2.20.7, community.docker 5.4.0; pin sesuai actual repository/compatibility, bukan memaksakan downgrade OS Python. Jika target Python terlalu lama untuk Ansible yang digunakan, siapkan interpreter terpisah yang didukung atau control node version compatible dan uji `ansible_python_interpreter`; executor masih memanggil `/usr/bin/python3`. Lihat [Ansible installation](https://docs.ansible.com/projects/ansible/latest/installation_guide/intro_installation.html).

### 6.2 Review source installer (read-only)

```fish
git switch main
git pull --ff-only
git log -1 --oneline
sed -n '1,220p' playbooks/install-cd.yaml
ls roles/deployment_transaction/files
python3 -m unittest discover -s roles/deployment_transaction/files -p 'test_*.py'
```

Installer baseline: `hosts: all`, `become: true`, explicit `cd_install_confirm`, one host, validated unique app slug list nonempty. Copies runtime, creates root dirs and `platform-cd`, password locked, installs exact sudoers, compiles Python, dan mengaktifkan `platform-cd-idle.timer`. Tidak memasang Docker, registry credential, target JSON, SSH public keys, app baseline, reverse proxy atau monitoring. Jika source live berubah, ikuti contract reviewed, jangan overwrite dengan contoh historis. `provision-production.yaml` bukan installer shared CD; review scope provisioning sebelum dipakai. Playbook legacy staging, backup dan retention lama serta role terkait sudah dihapus; gunakan shared runtime. Automated retention shared backup belum terbukti.

### 6.3 Inventory dan registration per host

**WSL Fish | platform-infra | main → `feat/register-vps-01` | root repo.**

```fish
git switch -c feat/register-vps-01
mkdir -p inventories/hosts/vps-01 deployments/hosts
micro inventories/hosts/vps-01/hosts.yaml
```

Contoh file lengkap `inventories/hosts/vps-01/hosts.yaml`:

```yaml
---
all:
  children:
    production:
      hosts:
        vps-01:
          ansible_host: vps-01
          ansible_user: operator
          ansible_python_interpreter: /usr/bin/python3
          ansible_become: true
```

`ansible_host: vps-01` menggunakan SSH alias bagian 4.2, jadi konfigurasi host key dan identity operator tetap berlaku. Gunakan nama dan user aktual. Jika alias tidak dipakai, masukkan hostname/IP dan port yang benar, tetap host-key checking aktif. Jangan commit local absolute private key path, password atau secrets. Inventory production existing tidak diubah. Group `production` pada inventory ini hanya untuk host baru; jangan gabungkan multiple inventories saat installer.

**File:** `deployments/hosts/vps-01.yaml`:

```yaml
---
cd_applications:
  - expense-tracker
```

`expense-tracker` adalah contoh first app slug yang direncanakan, bukan app yang telah dibuat. Ganti dengan actual slug unik. Installer tidak menerima empty list. Jika belum tahu aplikasi pertama, berhenti di host runtime readiness; jangan buat grant palsu. Ketika menambah aplikasi, pertahankan seluruh list existing host tersebut. Host existing tetap menggunakan `deployments/cd-targets.yaml`. Jangan memasukkan aplikasi host lain ke daftar host baru kecuali sedang melakukan migration terencana.

```fish
ansible-inventory -i inventories/hosts/vps-01/hosts.yaml --graph
ansible-playbook -i inventories/hosts/vps-01/hosts.yaml playbooks/install-cd.yaml --syntax-check
ansible -i inventories/hosts/vps-01/hosts.yaml vps-01 -m ansible.builtin.ping -K
```

Expected satu host, ping pong. `ansible.builtin.ping` menguji SSH/Python, bukan ICMP. Contoh memakai `-K` untuk become password; omit hanya bila policy sudo noninteractive sudah disetujui. Periksa validation workflow infra menerima konvensi path baru; jika tidak, sesuaikan path/schema validation secara reviewed, bukan skip tests.

```fish
git add inventories/hosts/vps-01/hosts.yaml deployments/hosts/vps-01.yaml
git commit -m "feat(infra): register vps-01 deployment host"
git push -u origin HEAD
gh pr create --base main --fill
gh pr checks --watch --interval 10
```

Setelah semua required checks lulus:

```fish
gh pr merge --squash --delete-branch
git switch main
git pull --ff-only
```

## 7. Instalasi shared runtime

**WSL Fish | platform-infra | main | root repo.** Pastikan host benar, tidak ada active lifecycle yang sedang berjalan. Periksa limit dengan `--list-hosts`. Jangan menjalankan installer terhadap seluruh inventory production.

```fish
ansible-playbook -i inventories/hosts/vps-01/hosts.yaml playbooks/install-cd.yaml --limit vps-01 --list-hosts
ansible-playbook -i inventories/hosts/vps-01/hosts.yaml playbooks/install-cd.yaml --limit vps-01 -e cd_install_confirm=true -e @deployments/hosts/vps-01.yaml -K
```

Hilangkan `-K` hanya bila operator memang memiliki sudo policy noninteractive yang disetujui. Password prompt tidak disimpan. Jangan gunakan check mode pada fresh host sebagai satu-satunya acceptance; task yang memerlukan file baru mungkin belum tersedia. `--diff` dapat menampilkan sensitive data pada role lain; tidak diperlukan.

**SSH target / Bash / sudo:**

```bash
sudo visudo -c
sudo id platform-cd
sudo passwd -S platform-cd
sudo /usr/bin/sudo -l -U platform-cd
sudo stat -c '%a %U:%G %n' /opt/platform-cd /opt/platform-cd/bin /opt/platform-cd/bin/entry.py /opt/platform-cd/bin/transaction.py /opt/platform-cd/bin/release.py /opt/platform-cd/bin/idle.py /opt/platform-cd/config /var/lib/platform-cd /var/lib/platform-cd-user /var/lib/platform-cd-user/.ssh /etc/sudoers.d/platform-cd
sudo /usr/bin/python3 -m py_compile /opt/platform-cd/bin/entry.py /opt/platform-cd/bin/transaction.py /opt/platform-cd/bin/release.py /opt/platform-cd/bin/idle.py
systemctl is-enabled platform-cd-idle.timer
systemctl is-active platform-cd-idle.timer
systemctl is-active platform-cd-status.timer
```

Expected: `platform-cd` tidak masuk Docker/sudo/wheel group; password locked; home dan .ssh root-owned 0755; `/opt/platform-cd` dan state root-only 0700; entry.py 0700, Python modules 0600; sudoers root 0440; timer `enabled` dan `active`. Sudo grants hanya `entry.py expense-tracker staging` dan `entry.py expense-tracker production` untuk daftar contoh. Tidak ada arbitrary shell, wildcard atau Docker command. `authorized_keys` belum ada sampai app onboarding; jangan menambahkan unrestricted public key. Jika password lock menghalangi public-key authentication pada OS tertentu, audit PAM/OpenSSH dan kebijakan account; jangan asal unlock password atau memberi interactive SSH. Uji exact forced-command setelah key diotorisasi. Perhatikan `namei -l` untuk parent paths; runtime trusted path menolak symlink, non-root owner dan group/world writable.

Rerun installer yang sama (di WSL, tanpa deployment aktif) dan pastikan idempotency `changed=0` jika tidak ada drift. Bila installer pertama failed, perbaiki penyebab dan audit partial changes dahulu, jangan reset host. Jangan anggap rollback installer otomatis; backup kode dan sudoers sebelum upgrade host existing.

**Checkpoint:** host siap menerima onboarding (installer, OS, authorization framework), tetapi belum siap deploy aplikasi sampai target JSON, baseline sehat dan key khusus app tersedia.

## 8. Layout aplikasi, bootstrap baseline, dan first deployment

Bagian ini menjembatani setup host ke onboarding server; lihat [Onboarding server](onboarding/server.md) A5–A10 untuk lengkapnya. Greenfield bootstrap adalah pekerjaan operator yang belum terotomasi penuh. Jangan mengarang `active.json` atau `previous.json`. Transaksi pertama membutuhkan satu service running healthy, digest yang dapat diidentifikasi, Compose config dan env tepercaya, serta database yang siap dibackup. First transaction dapat membuat evidence sequence pertama tanpa prior evidence; rollback ke previous verified release tersedia setelah release berbeda berikutnya.

### 8.1 Tentukan layout

Contoh fresh host, aplikasi `expense-tracker` yang menggunakan SQLite. Staging `18082`, production `18083`, app container port `8080`; cek konflik `ss -lntup` terlebih dahulu. Staging dan production project names, env, DB/volume terpisah. Reverse proxy public hanya ke production.

**SSH host / Bash / sudo:**

```bash
sudo install -d -o root -g root -m 0700 /srv/platform-staging/expense-tracker /srv/platform-production/expense-tracker
sudo install -d -o root -g root -m 0700 /opt/platform-cd/config/expense-tracker /var/backups/expense-tracker
```

Periksa parent paths (termasuk `/srv`) root-owned non-writable other/group, bukan symlink. Root app dirs 0700; env 0600. Jangan chmod recursive volume atau chown database existing. Untuk app yang menggunakan bind mount/SELinux, review storage contract dan labels; SQLite adapter baseline mengharapkan named volume dan SQLite file nyata di mount destination.

### 8.2 Compose contract contoh

Prasyarat: aplikasi aktual sudah lulus CI, published immutable image, Docker healthcheck nyata, UID/GID nonroot, `/api/health` dan business smoke, SQLite DB path `/app/data/db.sqlite`, volume ownership benar. Ilustrasi ini tidak menjamin semua image mempunyai UID 10001 atau healthcheck. Gunakan contract image aktual. Jika PostgreSQL/Flyway, ambil Compose dependency/smoke pattern dari Portfolio dan buat DB/Redis terpisah per env; jangan menyalin SQLite config.

**File server:** `/srv/platform-staging/expense-tracker/compose.staging.yaml`. Untuk production buat `/srv/platform-production/expense-tracker/compose.production.yaml` dengan isi serupa tetapi env dan project berbeda; executor menetapkan project name dari JSON. `APP_IMAGE` wajib digest nyata, bukan mutable latest. Jika image healthcheck tidak ada, tambahkan sesuai Dockerfile/test aplikasi sebelum bootstrap.

```yaml
services:
  app:
    image: ${APP_IMAGE:?APP_IMAGE is required}
    restart: unless-stopped
    user: '10001:10001'
    env_file: [.env]
    ports:
      - '127.0.0.1:${APP_PORT:?APP_PORT is required}:8080'
    volumes:
      - app-data:/app/data
    mem_limit: 512m
    cpus: 1.0
    pids_limit: 128
    security_opt:
      - no-new-privileges:true
volumes:
  app-data: {}
```

`.env` contoh (ganti `ACTUAL_DIGEST_64_HEX`; isi semua app-specific env yang dibutuhkan dan simpan root0600, jangan commit). Jangan menaruh secret di chat. File `/srv/platform-staging/expense-tracker/.env`:

```dotenv
APP_IMAGE=docker.io/rizz404/expense-tracker@sha256:ACTUAL_DIGEST_64_HEX
APP_PORT=18082
```

Production `.env` memakai `APP_PORT=18083` dan production runtime settings. Buat file dengan `sudoedit`, pastikan owner/mode secara eksplisit. Pada fresh host, setelah kedua Compose dan env dibuat: `sudo chown root:root /srv/platform-staging/expense-tracker/{compose.staging.yaml,.env} /srv/platform-production/expense-tracker/{compose.production.yaml,.env}` dan `sudo chmod 600 /srv/platform-staging/expense-tracker/{compose.staging.yaml,.env} /srv/platform-production/expense-tracker/{compose.production.yaml,.env}` (Bash/Zsh, jangan jalankan bila file belum ada). Jika editor memakai temp copy, pastikan tidak meninggalkan backup secret yang dapat dibaca user lain. Pastikan volume init dari image benar; jangan menggunakan UID host atau chown volume secara membabi buta. Gunakan root-only mount preparation teruji sesuai app contract dan SELinux. Private image: registry pull-only credential via secure prompt on target (`docker login --username ACTUAL_USER` as root, jangan letakkan token pada command args), audit root Docker config dan credential rotation.

### 8.3 Bootstrap dan verification (khusus fresh project)

**SSH target / Bash / sudo | cwd bebas.** Jangan menjalankan command ini untuk aplikasi existing yang sudah dikelola runtime. Pastikan image release provenance telah diverifikasi oleh operator dari CI sebelum pull, env valid, port/volume unik, tidak ada project name collision.

```bash
sudo docker compose -p expense-tracker-staging --project-directory /srv/platform-staging/expense-tracker --env-file /srv/platform-staging/expense-tracker/.env -f /srv/platform-staging/expense-tracker/compose.staging.yaml config --quiet
sudo docker compose -p expense-tracker-staging --project-directory /srv/platform-staging/expense-tracker --env-file /srv/platform-staging/expense-tracker/.env -f /srv/platform-staging/expense-tracker/compose.staging.yaml pull
sudo docker compose -p expense-tracker-staging --project-directory /srv/platform-staging/expense-tracker --env-file /srv/platform-staging/expense-tracker/.env -f /srv/platform-staging/expense-tracker/compose.staging.yaml up -d --no-build --pull never --wait --wait-timeout 90
curl -fsS http://127.0.0.1:18082/api/health
```

Untuk production baseline yang memang baru dan operator-approved, ulangi dengan `expense-tracker-production`, `/srv/platform-production/expense-tracker`, `18083`, dengan file `compose.production.yaml` (bukan `compose.staging.yaml`). Jangan memakai `up` tanpa service scope pada already-running managed project; ini initial provisioning saja. Jika DB migration/permission gagal, selesaikan di lab, jangan skip healthcheck. Backup baseline DB dan uji restore ke lab terpisah; tidak perlu menulis state palsu. Untuk existing apps, inventory dan preserve live contract sesuai onboarding A6, tidak menggunakan greenfield Compose ini.

### 8.4 Trusted config dan restricted key

Isi `/opt/platform-cd/config/expense-tracker/staging.json` (contoh, samakan dengan Compose dan verified actual app):

```json
{
  "application": "expense-tracker",
  "environment": "staging",
  "repository": "Rizz404/expense-tracker",
  "image_repository": "docker.io/rizz404/expense-tracker",
  "directory": "/srv/platform-staging/expense-tracker",
  "project": "expense-tracker-staging",
  "service": "app",
  "compose_files": ["/srv/platform-staging/expense-tracker/compose.staging.yaml"],
  "env_file": "/srv/platform-staging/expense-tracker/.env",
  "database": "sqlite",
  "sqlite_mount_destination": "/app/data",
  "sqlite_filename": "db.sqlite",
  "dependency_services": [],
  "smoke_urls": ["http://127.0.0.1:18082/api/health"],
  "promotion_enabled": false,
  "stop_after_promotion": true
}
```

`stop_after_promotion` membuat staging mati di luar proses deploy; hapus key ini dari production JSON. Production JSON: ubah environment, directory, project, env/compose paths (`compose.production.yaml`), smoke URL port `18083`; `promotion_enabled` tetap false sampai staging/production compatibility disetujui. Tambahkan business smoke URL yang benar, public HTTPS setelah domain ready. Nilai `database` yang didukung: `sqlite`, `postgresql-flyway`, `postgresql-goose` dan `stateless`.

**SSH host / Bash / sudo:**

```bash
sudo chown root:root /opt/platform-cd/config/expense-tracker/staging.json /opt/platform-cd/config/expense-tracker/production.json
sudo chmod 600 /opt/platform-cd/config/expense-tracker/staging.json /opt/platform-cd/config/expense-tracker/production.json
sudo python3 -m json.tool /opt/platform-cd/config/expense-tracker/staging.json > /dev/null
sudo python3 -m json.tool /opt/platform-cd/config/expense-tracker/production.json > /dev/null
```

Read-only preflight berdasarkan runtime contract:

```bash
sudo python3 - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, '/opt/platform-cd/bin')
import transaction as tx
from entry import load, trusted
for env in ('staging', 'production'):
    path = Path('/opt/platform-cd/config/expense-tracker') / (env + '.json')
    trusted(path)
    c = load(path)
    for f in [c['directory'], c['env_file'], *c['compose_files']]:
        trusted(f)
    tx.health(c)
    print(env, tx.identity(c), tx.schema(c), tx.runtime_contract(c), tx.dependencies(c))
PY
```

Tidak menulis active evidence. Jika live source tidak mempunyai fungsi tersebut atau contract berbeda, audit dahulu. Pastikan actual image digest sama dengan baseline approved, schema sehat, runtime nonroot, dependency IDs benar dan data isolated.

Buat dua deployment keys dari WSL sesuai onboarding A7. Tambahkan public keys ke root-owned `/var/lib/platform-cd-user/.ssh/authorized_keys`; jangan truncate keys existing. Forced commands masing-masing:

```text
restrict,command="/usr/bin/sudo -n /opt/platform-cd/bin/entry.py expense-tracker staging" ssh-ed25519 ACTUAL_STAGING_PUBLIC_KEY expense-tracker-staging-ci
restrict,command="/usr/bin/sudo -n /opt/platform-cd/bin/entry.py expense-tracker production" ssh-ed25519 ACTUAL_PRODUCTION_PUBLIC_KEY expense-tracker-production-ci
```

Public key placeholders harus diganti, key files per env berbeda. Root ownership 0644 dan parent dirs root0755. Jika SELinux enforcing, audit labeling untuk nonstandard home; gunakan `restorecon`/policy yang tepat, jangan disable SELinux untuk membuat login berhasil. Gunakan `sshd -T`/per-user effective config; `AuthorizedKeysFile` harus menunjuk ke file yang memang dikelola. Uji authentication melalui exact forced command, bukan interactive shell. Jangan memberikan Docker group atau password SSH kepada account ini.

### 8.5 Handoff ke onboarding server

Ikuti [Onboarding server](onboarding/server.md) A7–A10: host variables CD_HOST/CD_PORT, verified known_hosts, secrets env-specific, verifier policy actual job names, base record manifests, manual staging/production pilot, second distinct release untuk rollback target, lab negative/recovery/restore, kemudian automatic. Tidak perlu menjalankan ulang setup server ketika menambah app; cukup update full registration list host dan reinstall reviewed installer jika diperlukan. Untuk app existing yang migrate antar host, lakukan cutover state/DB/sequence/credentials/monitoring terencana; jangan menduplikasi app/env record atau memulai sequence dari 0 tanpa reconciliation.

## 9. Reverse proxy, DNS dan HTTPS

Optional untuk public web app. Jika host private, tidak perlu expose port 80/443. Jika host memakai control panel, gunakan mekanismenya; jangan memasang Nginx kedua pada port yang sama. Fresh standalone host: gunakan reverse proxy distro dan certificate manager yang disetujui. Berikut contoh Nginx, bukan file generated platform.

**SSH target / Bash / sudo | cwd bebas:** pilih satu OS.

```bash
sudo apt install nginx
```

RPM family:

```bash
sudo dnf install nginx
```

Sebelum enable, pastikan port 80/443 kosong atau proxy existing memang akan digunakan. Buat DNS A/AAAA `app.example.com` ke IP actual, jangan tambah AAAA tanpa IPv6 routing. Cek domain melalui provider DNS dan resolusi dari luar. File `/etc/nginx/conf.d/expense-tracker.conf` (pastikan include aktif di distro; ganti domain dan port):

```nginx
server {
    listen 80;
    server_name app.example.com;
    location / {
        proxy_pass http://127.0.0.1:18083;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Jika membutuhkan WebSocket/SSE/body limit, sesuaikan dengan app contract. Pada SELinux enforcing, Nginx proxy outbound memerlukan policy yang sesuai; Red Hat mendokumentasikan `sudo setsebool -P httpd_can_network_connect 1` (review scope perubahan boolean sebelum apply, tidak disable SELinux). [Red Hat Nginx guide](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/deploying_web_servers_and_reverse_proxies/setting-up-and-configuring-nginx_deploying-web-servers-and-reverse-proxies).

```bash
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
curl -fsS -H 'Host: app.example.com' http://127.0.0.1/api/health
```

TLS: pilih Certbot package yang didukung OS lewat [official Certbot instructions](https://certbot.eff.org/instructions). Pada Ubuntu/Debian dengan paket distro tersedia, contoh `sudo apt install certbot python3-certbot-nginx`; pada AlmaLinux/Rocky gunakan repositori/package atau metode yang direkomendasikan guide OS aktual (jangan menambah repo tanpa review). Setelah `certbot --version` dan plugin Nginx tersedia, DNS dan HTTP challenge reachable:

```bash
sudo certbot --nginx -d app.example.com
sudo nginx -t
sudo certbot renew --dry-run
curl -fsS https://app.example.com/api/health
```

Jangan gunakan domain contoh sungguhan. Certbot dapat mengubah Nginx config; backup file terkait, review diff, pastikan renewal timer aktif dan HTTPS redirect sesuai kebutuhan. DNS challenge alternatif bila port 80 tidak boleh dibuka; simpan token DNS terbatas. Staging tetap loopback/private, tidak wajib public domain. Jika reverse proxy managed oleh provider, ikuti prosedur provider dan validasi TLS actual, tidak membuat duplicate Nginx.

## 10. Monitoring terpusat

Tidak perlu menginstal Prometheus/Grafana penuh pada setiap server. Host monitoring existing dapat menambah external HTTPS probe dari `centralized-monitoring-deployment`. Untuk internal metrics lintas host, gunakan private network/VPN atau authenticated TLS exporter sesuai threat model, bukan expose metrics dan Docker socket secara publik. Internal loopback target tidak otomatis dapat dijangkau Prometheus host lain. Tambahkan node exporter jika membutuhkan metrics host, dengan binding/firewall/private connectivity teruji; deployment template existing perlu diadaptasi untuk remote targets. Jika memang membuat monitoring host terpisah, ikuti template [centralized-monitoring](https://github.com/Rizz404/centralized-monitoring), bukan copy secret config dari server lama.

**Operator | repo `centralized-monitoring-deployment` (private) | branch `feat/monitor-expense-tracker` | root repo di workstation tempat clone aktual tersedia.** Gunakan shell lokal yang sesuai. Edit `prometheus/targets/https.json`, append object sesuai schema existing tanpa mengganti target lama:

```json
{
  "targets": ["https://app.example.com/api/health"],
  "labels": {"project": "expense-tracker", "environment": "production", "service": "backend"}
}
```

Snippet adalah item pada JSON array existing; jangan mengganti seluruh file. Untuk metrics, review `prometheus/prometheus.yml` dan network actual; tambahkan job/target/rules yang tepat. PR dengan commit `feat(monitoring): register expense-tracker health probe`, validasi existing CI, merge. Apply ke live monitoring host mengikuti runbook repository, backup config, validate `promtool check config`, `promtool check rules`, `amtool check-config` sesuai perubahan; reload/recreate hanya service terkait bila perlu. Jangan restart seluruh server atau membuka Grafana/Prometheus ke internet tanpa auth.

Setelah apply, periksa Prometheus pada host monitoring. Nilai probe harus 1 dan exact target hadir; empty query bukan PASS. Pastikan alert routing sesuai kebutuhan (bukan sekadar no alerts saat ini). Target existing harus tetap healthy setelah penambahan target. Untuk PaaS, HTTPS monitoring boleh memakai jalur ini tanpa installer server.

## 11. Acceptance dan failure boundaries

| Checkpoint | Test / bukti | Expected |
|---|---|---|
| OS, disk, resource | Audit resource host, actual architecture image | Kompatibel, kapasitas memadai |
| Operator SSH | Verified host key, independent session, sudo | Lulus tanpa lockout |
| Docker/Compose | `hello-world`, capability, app health | Lulus, nonroot application |
| Installer | Syntax + tests + one host + install + rerun | Lulus, idempotent jika tidak drift |
| Authorization | `id`, `sudo -l`, root owner/modes, password locked | No Docker group / unrestricted sudo |
| Scope keys | Inspect forced commands; test staging key tidak dapat promote dan production key tidak dapat stage | Rejected dengan alasan authorization, bukan sekadar network failure |
| Bootstrap | Baseline trusted digest, env/path/health, DB/volume isolated | Lulus tanpa forged state |
| Backups | Backup checksum, isolated restore rehearsal | Lulus; tidak restore production |
| Transaction lab | Release A → B → rollback A, failure recovery; verify schema/deps/runtime | Isolated, no data loss, pending behavior benar |
| Release verification | Actual signed provenance, matching source/digest/order, stale rejection | Fail closed |
| Staging pilot | First shared release, actual health and record | Verified |
| Production pilot | Same staged digest, schema compatible, operator approval | Verified, no pending |
| Automatic | Normal PR merge → full main → stage → prod → records | No manual release metadata |
| Monitoring | Exact target `up`/`probe_success`, alert setup, public TLS | Healthy |
| Isolation | Check host lama dan records app lain | Tidak ada scope/port/record yang tertimpa |

Host install acceptance terpisah dari app/CD acceptance. Wrong-scope test dilakukan pada target lab dengan JSON valid dan scoped key, bukan arbitrary root execution. Gunakan test script existing `test_entry.py`, `test_transaction.py`, serta prosedur isolated recovery labs; jangan mengirim crafted fake release ke production. Status sebelum first successful deploy memang tidak memiliki `active.json`; ini bukan alasan membuat evidence palsu. Test rejection juga harus membuktikan jalur normal key bekerja setelah bootstrap. Simpan bukti tanggal, host alias, reviewed infra revision, version/architecture, run IDs, exact digest/revision/sequence, backup pointer dan monitoring, tanpa token/secret. Mark PASS hanya yang benar-benar diuji; tandai N/A atau pending dengan alasan.

## 12. Maintenance dan recovery

- Patch OS/Docker/Compose secara terencana, review release compatibility, ambil backup off-host, dan uji restart/reboot pada lab atau maintenance window. Jangan global prune, jangan hapus DB/volume, jangan restart semua containers untuk satu update. Audit disk, image retention dan backup retention secara scoped; pertahankan previous verified images/evidence. Backup memuat env/credentials, enkripsi dan akses minimum; checksum bukan pengganti restore rehearsal.
- Rotasi operator key, per-app/env SSH key, registry pull credential, provider credentials. Tambahkan key baru dengan scope yang sama, uji sebelum revoke lama; update verified known_hosts bila ada host key rotation yang sah. Jangan trust host key berubah tanpa konfirmasi out-of-band.
- Upgrade executor hanya dari reviewed `platform-infra` revision melalui `install-cd.yaml` dengan registration lengkap host tersebut, test compatibility caller lama, no active/pending transaction, backup kode/permission dan state sebelum perubahan. Jangan menyalin `entry.py` baru saja tanpa module yang cocok. Workflow pin tidak membekukan server runtime. Jangan memasang executor sebelum platform-infra PR #107 (`1feae8e`) pada host yang staging-nya dimatikan otomatis: versi lama menolak release baru bila staging mati.
- Jika deployment gagal, periksa runner failed steps, `last-error.log`, pending marker, actual container/health, schema dan backup. Jangan edit pending/active manually untuk memaksa retry. Jika record gagal tetapi runtime sehat, gunakan `sync-deployment-record.yaml` (no redeploy). Rollback application hanya ketika previous evidence dan schema compatibility lulus; DB restore tetap operator-controlled.
- Jika host hilang, restore backup melalui runbook, provision replacement host, reconcile actual evidence dan record sequence sebelum enable delivery. Baseline bukan HA atau automated disaster recovery. Jangan copy private keys dari GitHub ke host. Perubahan hostname/host key/port harus diperbarui pada environment app yang terdampak, bukan semua repo.
