set -eu
umask 077
stage=/var/cache/homelab-snapshot
restart=/run/restic-backups-homelab/restart-units
mkdir -p "$stage"
: > "$restart"
sync_service() {
    local name=$1
    shift
    if test "$name" = homelab-agent; then
        # Remove previously staged diagnostics only from the disposable mirror.
        set -- "$@" --delete-excluded --filter="merge $agentFilter"
    fi
    rsync -aH --delete "$@" "/var/lib/$name/" "$stage/$name/"
}
# Copy large repositories while online and resync the final changes while quiescent.
for name in forgejo homelab-agent homelab-telegram; do
    if test -d "/var/lib/$name"; then
        mkdir -p "$stage/$name"
        rc=0
        sync_service "$name" || rc=$?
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
        sync_service "$name" --checksum
    fi
done
while read -r unit; do systemctl start "$unit"; done < "$restart"
: > "$restart"
