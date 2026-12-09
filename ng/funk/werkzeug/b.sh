#!/bin/bash
# b.sh BOARD befehl...   |   b.sh -c BOARD quelle ziel   (Passwort nur aus tmpfs in die Umgebung)
export SSHPASS="$(cat "${HNAP_PW_DATEI:-/run/user/$(id -u)/hnap_pw}")"
O="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10"
if [ "$1" = "-c" ]; then exec sshpass -e scp $O "$3" root@"$2":"$4"; fi
if [ "$1" = "-g" ]; then exec sshpass -e scp $O root@"$2":"$3" "$4"; fi
B=$1; shift
exec sshpass -e ssh $O root@"$B" "$@"
