#!/usr/bin/env bash
set -euo pipefail

mkdir -p /migration-state
shopt -s nullglob
files=(/sql/V*.sql)

if (( ${#files[@]} == 0 )); then
  echo "ERROR: No /sql/V*.sql files found" >&2
  exit 1
fi

for file in "${files[@]}"; do
  name="$(basename "$file")"
  marker="/migration-state/${name}.applied"
  if [[ -f "$marker" ]]; then
    echo "SKIP: $name (already applied)"
    continue
  fi
  echo "APPLY: $name"
  clickhouse-client \
    --host clickhouse \
    --user "${CLICKHOUSE_USER}" \
    --password "${CLICKHOUSE_PASSWORD}" \
    --multiquery < "$file"
  touch "$marker"
  echo "DONE: $name"
done
