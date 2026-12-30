#!/usr/bin/env bash
# A runnable snapshot. Release tarballs use committed files at exactly the manifest pins.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd -P)"
version="$(cat "$root/VERSION")"
archive="$(realpath "${1:-$root/dist/openrec-model-$version.zip}")"
out="${2:-$root/dist}"
name="openrec-workspace-$version"
mkdir -p "$out"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
workspace="$tmp/$name"
export PYTHONDONTWRITEBYTECODE=1
unset OPENREC_DATA_DIR OPENREC_MODEL_ROOT OPENREC_REPLAY_EPOCH_SECONDS OPENREC_BUNDLE
python3 "$root/scripts/release/validate_distribution.py"
python3 - "$root" >"$tmp/repos" <<'PY'
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
manifest = json.loads((root / "release/openrec.json").read_text())
assert manifest["version"] == (root / "VERSION").read_text().strip()
print("openrec HEAD")
for name, component in manifest["components"].items():
    print(name, component["ref"])
PY
while read -r repo pin; do
  src="$root/../$repo"
  dest="$workspace/$repo"
  mkdir -p "$dest"
  if [[ "$version" == *-dev ]]; then
    # For local testing only. Never include ignored build products, caches or other repositories.
    git -C "$src" ls-files -z --cached --others --exclude-standard |
      rsync -a --from0 --files-from=- "$src/" "$dest/"
  else
    [[ "$repo" == openrec || "$pin" =~ ^[0-9a-f]{40}$ || "$pin" == "v$version" ]]
    [[ "$(git -C "$src" rev-parse HEAD)" == "$(git -C "$src" rev-parse "$pin^{commit}")" ]]
    git -C "$src" archive "$pin" | tar -xf - -C "$dest"
  fi
done <"$tmp/repos"

MODE=cluster
SCRIPT_DIR="$workspace/openrec/deploy/cluster"
source "$SCRIPT_DIR/../common/startup.sh"
source "$OPENREC_ROOT/scripts/lib/java.sh"
openrec_setup_java
MVN="$(command -v mvn)"
python3 "$OPENREC_ROOT/model/bundle.py" install "$archive"
"$OPENREC_ROOT/init/tools/ensure-model-artifacts.sh" --check-only
openrec_prepare_build
openrec_build_java
bundle="$DEPLOY_DIR/bundle"
mkdir "$bundle"
cp "$OPENREC_ROOT/VERSION" "$bundle/"
cp "$BUILD_DIR"/openrec/web/target/rec-example-web-*.jar "$bundle/web.jar"
cp "$BUILD_DIR"/openrec/init/target/*-jar-with-dependencies.jar "$bundle/init.jar"
cp "$BUILD_DIR"/data-processor/spark/target/rec-spark-*.jar "$bundle/spark.jar"
(cd "$bundle" && sha256sum VERSION *.jar >SHA256SUMS)
rm -rf -- "$STATE_DIR"
for action in start stop doctor; do
  printf '#!/usr/bin/env bash\nexec "$(dirname "$0")/openrec/deploy/%s.sh" "$@"\n' "$action" >"$workspace/$action.sh"
  chmod +x "$workspace/$action.sh"
done
# Spark packages these files with Python zipfile, which cannot encode pre-1980 dates.
# Fix the timestamp to 2000-01-01 UTC for reproducible archives in every time zone.
tar --sort=name --mtime=@946684800 --owner=0 --group=0 --numeric-owner -C "$tmp" -cf - "$name" |
  gzip -n >"$tmp/$name.tar.gz"
mv "$tmp/$name.tar.gz" "$out/"
(cd "$out" && sha256sum "$name.tar.gz" >"$name.sha256")
echo "Created $out/$name.tar.gz"
