#!/bin/bash
# Ryzom Core Astra pilot: point the generated development shard at the public host name.
# Runs on the VM host (not in the container), after b3_shard_dev.py wrote pipeline/shard_dev.
#   PUBLIC_HOST  public DNS name of the VM (default 176-108-243-156.sslip.io)
#   RC_HOST_ROOT quick start root on the host (default /opt/ryzom/root), mounted as /srv/ryzom in the container
set -euo pipefail
PUBLIC_HOST="${PUBLIC_HOST:-176-108-243-156.sslip.io}"
RC_HOST_ROOT="${RC_HOST_ROOT:-/opt/ryzom/root}"
CADDY_CERTS=/var/lib/caddy/.local/share/caddy/certificates/acme-v02.api.letsencrypt.org-directory/$PUBLIC_HOST

# 1. QUIC certificate of the frontends: the Let's Encrypt certificate Caddy keeps renewed for the same name
install -d -m 700 -o "$(stat -c %u "$RC_HOST_ROOT")" "$RC_HOST_ROOT/certs"
install -m 644 -o "$(stat -c %u "$RC_HOST_ROOT")" "$CADDY_CERTS/$PUBLIC_HOST.crt" "$RC_HOST_ROOT/certs/fullchain.pem"
install -m 600 -o "$(stat -c %u "$RC_HOST_ROOT")" "$CADDY_CERTS/$PUBLIC_HOST.key" "$RC_HOST_ROOT/certs/privkey.pem"

# 2. Frontends announce the public name to the welcome service, and serve QUIC with that certificate
for cfg in "$RC_HOST_ROOT"/pipeline/shard_dev/fes_mainland_0*/frontend_service.cfg; do
	sed -i -E "s|^FSListenHost = \"[^\"]*\";|FSListenHost = \"$PUBLIC_HOST\";|" "$cfg"
	sed -i -E '/^(QuicCertificate|QuicPrivateKey) = /d' "$cfg"
	printf 'QuicCertificate = "/srv/ryzom/certs/fullchain.pem";\nQuicPrivateKey = "/srv/ryzom/certs/privkey.pem";\n' >> "$cfg"
	grep -nE '^(FSListenHost|QuicCertificate|QuicPrivateKey)' "$cfg"
done

# 3. HTTPS entry: Caddy on 443 in front of the nginx of the quick start (127.0.0.1:9042).
#    The Windows client package is served from /opt/ryzom/dist under a secret path, when the token exists.
DOWNLOAD=""
if [ -s /opt/ryzom/secrets/download_token ]; then
	TOKEN="$(tr -d '[:space:]' < /opt/ryzom/secrets/download_token)"
	DOWNLOAD="	handle_path /download/$TOKEN/* {
		root * /opt/ryzom/dist
		file_server
	}"
fi
cat > /etc/caddy/Caddyfile <<EOF
$PUBLIC_HOST {
	encode gzip
$DOWNLOAD
	reverse_proxy 127.0.0.1:9042
}
EOF
systemctl reload caddy

# 4. The web stack of the quick start listens on all addresses: only the local proxy may reach it
for port in 9040 9041 9042; do
	iptables -C INPUT -p tcp --dport $port ! -i lo -j DROP 2>/dev/null || iptables -I INPUT -p tcp --dport $port ! -i lo -j DROP
done
echo "public host: $PUBLIC_HOST"
