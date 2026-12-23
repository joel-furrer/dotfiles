set -eu
umask 077
stage=/var/cache/homelab-snapshot
restart=/run/restic-backups-homelab/restart-units
mkdir -p "$stage"
: > "$restart"
# Copy large repositories while online and resync the final changes while quiescent.
for name in forgejo homelab-agent homelab-telegram; do
    if test -d "/var/lib/$name"; then
        mkdir -p "$stage/$name"
        rc=0
        rsync -aH --delete "/var/lib/$name/" "$stage/$name/" || rc=$?
        test "$rc" -eq 0 || test "$rc" -eq 24
    fi
done
# Quiesce only when the worker is idle. On contention the existing timer retries.
exec 9</run/homelab-jobs.lock
flock --exclusive --nonblock 9 || exit 1
for unit in homelab-telegram homelab-agent forgejo; do
    if systemctl is-active --quiet "$unit.service"; then
        echo "$unit.service" >> "$restart"
        systemctl stop "$unit.service"
    fi
done
for name in forgejo homelab-agent homelab-telegram; do
    if test -d "/var/lib/$name"; then
        rsync -aH --checksum --delete "/var/lib/$name/" "$stage/$name/"
    fi
done
while read -r unit; do systemctl start "$unit"; done < "$restart"
: > "$restart"
