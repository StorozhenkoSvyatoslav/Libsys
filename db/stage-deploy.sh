#!/bin/bash
set -euo pipefail
[[ $# == 1 ]]
read -r tag reference extra <<< "$1"
[[ -z "$extra" && "$tag" =~ ^tc-[0-9]+$ && "$reference" =~ ^[0-9a-f]{64}$ ]]

exec 9>/run/lock/libsys-stage-deploy.lock
flock -w 120 9
cd /etc/libsys-stage
export LIBSYS_TAG="$tag"
image="svyatoslavstorozhenko/libsys:${tag}"
docker compose pull app
docker run --rm --network none --mount type=volume,source=libsys-stage_data,target=/app/instance \
  "$image" python -m db.manage checked-upgrade "$reference"
docker compose up -d --wait --wait-timeout 120
docker compose ps
curl -fsS http://127.0.0.1:8080/api/library-notices
curl -fsS http://127.0.0.1:8080/health/schema
