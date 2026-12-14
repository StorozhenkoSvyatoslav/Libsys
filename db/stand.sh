#!/bin/bash
set -euo pipefail

stand=${1:?Expected test or prod}
tag=${2:?Expected Docker Hub tag}
action=${3:-manual}
case "$stand" in
  test) port=8080 ;;
  prod) port=8082 ;;
  *) exit 2 ;;
esac
[[ "$tag" =~ ^(tc|prod)-[0-9]+$ ]]
volume="libsys-${stand}_data"
name="libsys-${stand}-app"
image="svyatoslavstorozhenko/libsys:${tag}"
mount="type=volume,source=${volume},target=/app/instance"

run() { docker run --rm --network none --mount "$mount" "$image" "$@"; }
live_check() {
  for attempt in $(seq 1 50); do
    if docker exec "$name" python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:5000/api/library-notices", timeout=3).read().decode())' 2>/dev/null; then
      docker exec "$name" python -m db.manage status
      return 0
    fi
    sleep 2
  done
  docker logs --tail 25 "$name"
  return 1
}
deploy() {
  if docker container inspect "$name" >/dev/null 2>&1; then
    docker rm -f "$name"
  fi
  docker run -d --restart unless-stopped --name "$name" -p "${port}:5000" --mount "$mount" "$image"
  live_check
}

case "$action" in
  manual)
    docker pull --quiet "$image"
    run flask --app app init-db
    run python -m db.manage upgrade
    deploy
    ;;
  backup)
    [[ "$stand" == prod ]]
    docker pull --quiet "$image"
    filename="/backups/${tag}-$(date -u +%Y%m%dT%H%M%SZ).db"
    docker run --rm --network none --mount "$mount,readonly" \
      --mount type=volume,source=libsys-prod_backups,target=/backups "$image" python -m db.manage backup "$filename"
    ;;
  checked)
    [[ "$stand" == prod ]]
    reference=${4:?Missing stage schema fingerprint}
    [[ "$reference" =~ ^[0-9a-f]{64}$ ]]
    run python -m db.manage checked-upgrade "$reference"
    deploy
    ;;
  *) exit 2 ;;
esac
