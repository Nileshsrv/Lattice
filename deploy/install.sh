#!/usr/bin/env sh
# One-command install of Lattice on a fresh Ubuntu/Debian VPS (run as root).
#
#   curl -fsSL https://raw.githubusercontent.com/Nileshsrv/Lattice/main/deploy/install.sh \
#     | sudo sh -s -- lattice.nileshsrv.cv you@example.com
#
# Arguments: <domain> <email for Let's Encrypt notices>
# Re-running it updates the code and restarts; an existing .env is kept.
set -eu

DOMAIN="${1:?usage: install.sh <domain> <email>}"
EMAIL="${2:?usage: install.sh <domain> <email>}"
DIR=/opt/lattice
REPO=https://github.com/Nileshsrv/Lattice.git

if [ "$(id -u)" -ne 0 ]; then
  echo "run as root (or with sudo)" >&2
  exit 1
fi

echo "==> packages"
apt-get update -qq
apt-get install -y -qq git curl ca-certificates openssl >/dev/null

if ! command -v docker >/dev/null 2>&1; then
  echo "==> installing Docker"
  curl -fsSL https://get.docker.com | sh
fi

# Building the image (npm + scipy + Chromium) needs more than 2 GB on small VPSes.
MEM_MB=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
if [ "$MEM_MB" -lt 3500 ] && ! swapon --show | grep -q .; then
  echo "==> adding a 2 GB swap file (RAM is ${MEM_MB} MB)"
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "==> code"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" pull --ff-only
else
  git clone "$REPO" "$DIR"
fi
cd "$DIR"

if [ ! -f .env ]; then
  echo "==> writing .env"
  CODE=$(openssl rand -hex 12)
  cat > .env <<EOF
LATTICE_DOMAIN=$DOMAIN
ACME_EMAIL=$EMAIL
LATTICE_ALLOW_SIGNUP=true
LATTICE_SIGNUP_CODE=$CODE
EOF
  chmod 600 .env
fi

# Open the web ports if ufw is active.
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow 80/tcp >/dev/null
  ufw allow 443/tcp >/dev/null
  ufw allow 443/udp >/dev/null
fi

# Oracle Cloud Ubuntu images ship iptables rules that REJECT everything but SSH
# (saved in /etc/iptables/rules.v4). Insert ACCEPTs ahead of that REJECT and
# persist them. The VCN security list must also allow 80/443 (console step).
if [ -f /etc/iptables/rules.v4 ] && iptables -S INPUT 2>/dev/null | grep -q -- "-j REJECT"; then
  echo "==> opening 80/443 in iptables (Oracle Cloud image)"
  for rule in "-p tcp --dport 80" "-p tcp --dport 443" "-p udp --dport 443"; do
    # shellcheck disable=SC2086
    iptables -C INPUT -m state --state NEW $rule -j ACCEPT 2>/dev/null \
      || iptables -I INPUT 1 -m state --state NEW $rule -j ACCEPT
  done
  if command -v netfilter-persistent >/dev/null 2>&1; then
    netfilter-persistent save >/dev/null 2>&1 || true
  else
    iptables-save > /etc/iptables/rules.v4
  fi
fi

echo "==> building and starting (first build takes several minutes)"
docker compose up -d --build

IP4=$(curl -fsS4 https://api.ipify.org 2>/dev/null || echo "<this server's IPv4>")
echo
echo "Lattice is starting."
echo "  DNS record needed:  A record for $DOMAIN  ->  $IP4   (at your DNS provider)"
echo "  Then open:          https://$DOMAIN   (HTTPS is issued once DNS resolves)"
echo "  Invite code:        $(grep '^LATTICE_SIGNUP_CODE=' .env | cut -d= -f2)"
echo "  Logs:               cd $DIR && docker compose logs -f"
echo "  Nightly backup:     add to crontab:  0 3 * * * cd $DIR && sh deploy/backup.sh /var/backups/lattice"
