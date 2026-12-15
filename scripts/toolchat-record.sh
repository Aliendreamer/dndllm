#!/usr/bin/env bash
# Put our question batches to the DndMcpAICsharpFun app (Ministral answers) while the relay records.
#   scripts/toolchat-record.sh        # every batch without a report
#   scripts/toolchat-record.sh 1      # at most 1 batch
# Ctrl-C any time: a batch with a report is done, the same command goes on with the next one.
# First (README, Tool conversations): write the questions, start the relay, start the app with
# configs/toolchat/app-override.yml. About 8 minutes of GPU per batch.
# As the app's own Tools/ModelEval/run-full.sh: its admin key is read inside the container and
# never leaves it. Nothing in the app's folder is written except its usual build output.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")/.."
most=${1:-999}
data=${TOOLCHAT_DIR:-data/toolchat}
relay=${TOOLCHAT_RELAY:-http://172.17.0.1:11435}
app=${APP_CONTAINER:-dndmcpaicsharpfun-app-1}
app_repo=${APP_REPO:-../DndMcpAICsharpFun}
max_infra=5 # questions of a batch that may fail for technical reasons

fail() { echo "FAIL  $1" >&2; echo "      $2" >&2; exit 1; }
# no file yet counts as 0, not as an error
recorded() { { cat "$data"/raw/*.jsonl 2>/dev/null || true; } | wc -l; }

[[ $most =~ ^[0-9]+$ ]] || fail "the number of batches must be a number, got '$most'" "nothing was asked"
ls "$data"/questions/batch-*.json >/dev/null 2>&1 ||
  fail "no questions in $data/questions" "run: uv run dndllm toolchat questions"
curl -fsS -m 5 -o /dev/null "$relay/api/version" 2>/dev/null ||
  fail "no relay (or no Ollama behind it) at $relay" "start: uv run dndllm toolchat relay --to http://<Ollama>:11434"
folder=$(curl -fsS -m 5 "$relay/__relay") || fail "$relay is not our relay" "what listens there?"
[ "$folder" = "$(realpath -m "$data/raw")" ] ||
  fail "the relay records in $folder, not in $data/raw" "start it from this project's folder"
base=$(docker exec "$app" printenv Ollama__BaseUrl) ||
  fail "cannot reach the app container $app" "is it running?"
[[ $base == *:"${relay##*:}" ]] ||
  fail "the app talks to $base, not to the relay" "start it with configs/toolchat/app-override.yml"

out=$(mktemp -d)
remote=/tmp/dndllm-toolchat-$$
cleanup() {
  rm -rf "${out:?}"
  # Ctrl-C ends docker's client, not the questions in the container: end them too
  docker exec -u 0 "$app" sh -c "kill \$(cat $remote/pid)" >/dev/null 2>&1 || true
  docker exec -u 0 "$app" rm -rf "$remote" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "Building the app's eval tool..."
dotnet publish "$app_repo/Tools/ModelEval" -c Release -o "$out/bin" -v q --nologo >"$out/build.log" 2>&1 ||
  { tail -20 "$out/build.log"; fail "the eval tool does not build" "nothing was asked"; }
rm -rf "$out/bin/Config" # a publish carries the app's settings along; the tool does not need them
docker exec "$app" mkdir -p "$remote"
docker cp -q "$out/bin" "$app:$remote/bin"
mkdir -p "$data/reports"

done_now=0
for questions in "$data"/questions/batch-*.json; do
  name=$(basename "$questions")
  [ -f "$data/reports/$name" ] && { echo "$name: already recorded"; continue; }
  [ "$done_now" -lt "$most" ] || break
  echo "$name: asking..."
  before=$(recorded)
  docker exec "$app" mkdir -p "$remote/$name"
  docker cp -q "$questions" "$app:$remote/$name/questions.json"
  # its exit code also says "worse than last time" (2) and "some questions failed" (1)
  docker exec -w /app "$app" sh -c '
    key() { sed -n "/\"Admin\"/,/}/s/.*\"ApiKey\" *: *\"\([^\"]*\)\".*/\1/p" "$1" | head -1; }
    ADMIN_API_KEY=$(key "/app/Config/appsettings.${ASPNETCORE_ENVIRONMENT:-Production}.json")
    [ -n "$ADMIN_API_KEY" ] || ADMIN_API_KEY=$(key /app/Config/appsettings.json)
    export ADMIN_API_KEY
    echo $$ > "$1"; dll=$2; shift 2
    exec dotnet "$dll" "$@"' sh "$remote/pid" "$remote/bin/ModelEval.dll" --mode full --count 0 --runs 1 \
    --canonical-dir /books/canonical --manual "$remote/$name/questions.json" \
    --reports-dir "$remote/$name/reports" || true
  report=$(docker exec "$app" sh -c "ls -1 $remote/$name/reports 2>/dev/null | tail -1")
  [ -n "$report" ] || fail "$name gave no report" "see the lines above; run the same command again"
  docker cp -q "$app:$remote/$name/reports/$report" "$out/$name"
  infra=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("infraErrors", 0))' "$out/$name")
  [ "$infra" -le "$max_infra" ] ||
    fail "$name: $infra questions failed for technical reasons, not kept" "check the app and Ollama, then run it again"
  [ "$(recorded)" -gt "$before" ] ||
    fail "$name: the relay recorded nothing, not kept" "does the app really use the relay?"
  cp "$out/$name" "$data/reports/$name.tmp" && mv "$data/reports/$name.tmp" "$data/reports/$name"
  done_now=$((done_now + 1))
  echo "$name: done ($(( $(recorded) - before )) calls recorded)"
done
echo "Next: uv run dndllm toolchat build"
