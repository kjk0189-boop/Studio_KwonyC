#!/bin/sh
set -eu

release=$1
archive_hash=$2
case "$release" in ''|*[!a-zA-Z0-9-]*) exit 2;; esac
case "$archive_hash" in ''|*[!a-f0-9]*) exit 2;; esac
[ "${#archive_hash}" -eq 64 ]
[ "$(id -u)" -eq 0 ]
stage=/home/ubuntu/.studio-kwonyc-deploy
root=/opt/studio-kwonyc-blog
destination="$root/releases/$release"
archive="$stage/blog-$release.tar.gz"
fragment_dir=/etc/caddy/studio-kwonyc-blog
fragment="$fragment_dir/admin.caddy"
config=/etc/caddy/Caddyfile
unit=/etc/systemd/system/studio-kwonyc-blog.service
backup="$root/backups/$release"
secret_dir=/etc/studio-kwonyc-blog
secret="$secret_dir/initial-password"
previous=$(readlink "$root/current" || true)

printf '%s  %s\n' "$archive_hash" "$archive" | sha256sum -c -
install -d -m 0755 "$destination" "$fragment_dir"
install -d -m 0700 "$backup"
cp -p "$config" "$backup/Caddyfile"
if [ -e "$unit" ]; then cp -p "$unit" "$backup/unit"; fi
if [ -e "$fragment" ]; then cp -p "$fragment" "$backup/fragment"; fi
if [ -e "$secret" ]; then cp -p "$secret" "$backup/secret"; fi
enabled=$(systemctl is-enabled studio-kwonyc-blog.service 2>/dev/null || true)
restore() {
    result=$?
    trap - EXIT HUP INT TERM
    if [ "$result" -ne 0 ]; then
        cp -p "$backup/Caddyfile" "$config"
        if [ -f "$backup/fragment" ]; then cp -p "$backup/fragment" "$fragment"; else rm -f "$fragment"; fi
        if [ -f "$backup/secret" ]; then cp -p "$backup/secret" "$secret"; else rm -f "$secret"; fi
        if [ -f "$backup/unit" ]; then cp -p "$backup/unit" "$unit"; else rm -f "$unit"; fi
        if [ -n "$previous" ]; then
            ln -s "$previous" "$root/rollback-$release"
            mv -Tf "$root/rollback-$release" "$root/current"
        else
            rm -f "$root/current"
        fi
        [ "$enabled" = enabled ] || systemctl disable studio-kwonyc-blog.service >/dev/null 2>&1 || true
        systemctl daemon-reload
        if [ -n "$previous" ]; then systemctl restart studio-kwonyc-blog.service || true; else systemctl stop studio-kwonyc-blog.service || true; fi
        systemctl reload caddy || true
        echo 'Blog installation failed; configuration restored.' >&2
    fi
    exit "$result"
}
trap restore EXIT
trap 'exit 1' HUP INT TERM

tar -xzf "$archive" -C "$destination" --no-same-owner
test -s "$destination/server.py"
test -s "$destination/admin.html"
test -s "$destination/practice/index.html"
if [ ! -f "$secret" ]; then
    IFS= read -r initial || { echo "Missing initial password hash." >&2; exit 1; }
    initial=$(printf %s "$initial" | tr -d '\r')
    printf '%s\n' "$initial" | grep -Eq '^[a-f0-9]{32}:[a-f0-9]{128}$'
    install -d -m 0700 "$secret_dir"
    (umask 077; printf '%s\n' "$initial" > "$secret")
fi
cat > "$fragment" <<'CADDY'
@blogAdmin path /admin /admin/*
@blogPublic path /blog/* /sitemap.xml /rss.xml
@coding path /coding /coding/*
handle @coding {
    header X-Robots-Tag "noindex"
    reverse_proxy 127.0.0.1:4191 {
        header_up -Authorization
        header_up X-Kwonyc-Coding-IP {http.request.remote.host}
    }
}
handle @blogAdmin {
    @adminRoot path /admin
    redir @adminRoot /admin/ 308
    reverse_proxy 127.0.0.1:4191 {
        header_up -Authorization
        header_up -X-Kwonyc-Admin
    }
}
handle @blogPublic {
    reverse_proxy 127.0.0.1:4191 {
        header_up -Authorization
        header_up -X-Kwonyc-Admin
    }
}
CADDY
chown root:caddy "$fragment"
chmod 640 "$fragment"
if ! grep -Fq 'import /etc/caddy/studio-kwonyc-blog/*.caddy' "$config"; then
    grep -Eq '^studiokwonyc\.com \{$' "$config"
    sed '/^studiokwonyc\.com {$/a\    import /etc/caddy/studio-kwonyc-blog/*.caddy' "$config" > "$backup/candidate"
    cp "$backup/candidate" "$config"
fi
caddy validate --config "$config" --adapter caddyfile >/dev/null
cat > "$unit" <<'UNIT'
[Unit]
Description=Studio KWONYC Blog
After=network.target

[Service]
Type=simple
DynamicUser=yes
StateDirectory=studio-kwonyc-blog
LoadCredential=initial-password:/etc/studio-kwonyc-blog/initial-password
Environment=KWONYC_DB=/var/lib/studio-kwonyc-blog/blog.sqlite3
Environment=KWONYC_SITE=/srv/studio-kwonyc/current
WorkingDirectory=/opt/studio-kwonyc-blog/current
ExecStart=/usr/bin/python3 /opt/studio-kwonyc-blog/current/server.py
Restart=on-failure
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT
ln -s "$destination" "$root/current-$release"
mv -Tf "$root/current-$release" "$root/current"
systemctl daemon-reload
systemctl restart studio-kwonyc-blog.service
attempts=0
until curl -fsS --max-time 2 http://127.0.0.1:4191/blog/ >/dev/null; do
    attempts=$((attempts + 1))
    [ "$attempts" -lt 10 ]
    sleep 1
done
systemctl enable studio-kwonyc-blog.service >/dev/null
systemctl reload caddy
curl -fsS --resolve studiokwonyc.com:443:127.0.0.1 https://studiokwonyc.com/blog/ >/dev/null
for path in /sitemap.xml /rss.xml; do
    curl -fsSI --resolve studiokwonyc.com:443:127.0.0.1 "https://studiokwonyc.com$path" >/dev/null
done
code=$(curl -sS -o /dev/null -w '%{http_code}' --resolve studiokwonyc.com:443:127.0.0.1 https://studiokwonyc.com/admin/)
[ "$code" = 303 ]
curl -fsS --resolve studiokwonyc.com:443:127.0.0.1 https://studiokwonyc.com/admin/login/ >/dev/null
for path in /coding /coding/ /coding/index.html; do
    result=$(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' --resolve studiokwonyc.com:443:127.0.0.1 "https://studiokwonyc.com$path")
    [ "$result" = '303 https://studiokwonyc.com/admin/login/' ]
done
for path in /coding/problems.json /coding/api/session; do
    code=$(curl -sS -o /dev/null -w '%{http_code}' --resolve studiokwonyc.com:443:127.0.0.1 "https://studiokwonyc.com$path")
    [ "$code" = 401 ]
done
trap - EXIT HUP INT TERM
printf 'BLOG_RELEASE=%s\n' "$release"
