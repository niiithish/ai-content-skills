#!/usr/bin/env bash
# Set up (or update) a video project in any style.
#
#   init-project.sh /abs/client-folder video-1 --style photoreal
#   init-project.sh /abs/client-folder video-2 --update-scripts
#   init-project.sh /abs/client/video-2 . --style pixar-3d
#   init-project.sh /abs/client video-3 --style ai-singing --look claymation   (sung ad: --look is the picture style, default pixar-3d)
#
# Supported --style values:
#   photoreal | pixar-3d | claymation | talking-head | ai-singing |
#   ai-drama | medical-cgi | hybrid-ugc | storybook-2d
#   (aliases: animated -> pixar-3d, clay -> claymation)
#
# Creates, without overwriting anything that exists:
#   AGENTS.md                         client rules, look, sheets, decisions
#   brief/                            client brief files
#   assets/characters/ environments/ props/
#   video-N/PROJECT_STATE.json        anti-compaction state & engine config
#   video-N/project.conf              batch concurrency & RPM
#   video-N/scenes/stills-batch.json  video-N/clips/clips-batch.json
#   video-N/edit/ review/ deliverables/ .flow/
#   video-N/scripts/make.py prompts.py risks.py   copied from the skill (--update-scripts refreshes them)
#   video-N/spec/shots.py             the shot spec prompts.py builds every still/clip prompt from
set -euo pipefail

ROOT=""; VIDEO_NAME=""; UPDATE=0; STYLE=photoreal; LOOK=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --update-scripts) UPDATE=1 ;;
    --style) STYLE="${2:?--style requires a style name}"; shift ;;
    --look) LOOK="${2:?--look requires a picture style}"; shift ;;
    *) if [[ -z "$ROOT" ]]; then ROOT="$1"; elif [[ -z "$VIDEO_NAME" ]]; then VIDEO_NAME="$1"; fi ;;
  esac
  shift
done

# Backward-compatible aliases
[[ "$STYLE" == "animated" ]] && STYLE="pixar-3d"
[[ "$STYLE" == "clay" ]] && STYLE="claymation"

[[ -n "$ROOT" ]] || { echo "usage: init-project.sh /abs/client-folder [video-N|.] [--style STYLE] [--update-scripts]" >&2; exit 2; }
case "$STYLE" in
  photoreal|pixar-3d|claymation|talking-head|ai-singing|ai-drama|medical-cgi|hybrid-ugc|storybook-2d) ;;
  *) echo "unsupported --style '$STYLE'. Use: photoreal, pixar-3d, claymation, talking-head, ai-singing, ai-drama, medical-cgi, hybrid-ugc, storybook-2d" >&2; exit 2 ;;
esac

# ai-singing is the audio format; the pictures still need a visual style (--look)
SPEC_STYLE="$STYLE"
if [[ "$STYLE" == "ai-singing" ]]; then
  SPEC_STYLE="${LOOK:-pixar-3d}"
  case "$SPEC_STYLE" in pixar-3d|claymation|photoreal|medical-cgi) ;;
    *) echo "--look '$SPEC_STYLE': a sung ad's pictures use pixar-3d, claymation, photoreal or medical-cgi" >&2; exit 2 ;; esac
  [[ -z "$LOOK" ]] && echo "note: sung ad pictures default to pixar-3d (pass --look claymation|photoreal|medical-cgi to change)"
elif [[ -n "$LOOK" ]]; then
  echo "note: --look only applies with --style ai-singing; ignored" >&2
fi

VIDEO_NAME="${VIDEO_NAME:-video-1}"
SKILL=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$ROOT"
ROOT=$(cd "$ROOT" && pwd)
VIDEO="$ROOT/$VIDEO_NAME"
REL="$VIDEO_NAME/"
[[ "$VIDEO_NAME" == "." ]] && VIDEO="$ROOT" && REL=""

made() { echo "created $1"; }

mkdir -p "$ROOT"/brief "$ROOT"/assets/{characters,environments,props} \
         "$VIDEO"/{scenes,clips,edit,review,scripts,deliverables,.flow}
[[ "$STYLE" == "talking-head" || "$STYLE" == "hybrid-ugc" ]] && mkdir -p "$VIDEO"/audio/{original,voice-changed}
[[ "$STYLE" == "ai-singing" ]] && mkdir -p "$VIDEO"/song "$VIDEO"/voiceover/slices

if [[ ! -e "$ROOT/AGENTS.md" ]]; then
  sed "s/{{STYLE}}/$STYLE/g" "$SKILL/templates/AGENTS.md" > "$ROOT/AGENTS.md"
  made AGENTS.md
fi

if [[ ! -e "$VIDEO/PROJECT_STATE.json" ]]; then
  PROJ_LABEL="$(basename "$ROOT")/$VIDEO_NAME"
  python3 - "$SKILL/templates/PROJECT_STATE.json" "$VIDEO/PROJECT_STATE.json" "$PROJ_LABEL" "$STYLE" "$SPEC_STYLE" <<'PY'
import json, sys
src, dst, label, style, look = sys.argv[1:]
st = json.load(open(src))
st["project"], st["style"] = label, style
if style == "ai-singing":
    st["look"] = look            # the picture style module to load beside ai-singing.md
else:
    st.pop("song", None)         # only sung ads have takes and a head trim
json.dump(st, open(dst, "w"), indent=2)
open(dst, "a").write("\n")
PY
  made "${REL}PROJECT_STATE.json"
fi

[[ -e "$VIDEO/PLAN.md" ]] || echo "note: no PLAN.md yet in $VIDEO: plan the video with the video-plan skill first"

for m in scenes/stills-batch.json clips/clips-batch.json; do
  [[ -e "$VIDEO/$m" ]] || { printf '{\n  "jobs": []\n}\n' > "$VIDEO/$m"; made "$REL$m"; }
done

if [[ ! -e "$VIDEO/project.conf" ]]; then
  cat > "$VIDEO/project.conf" <<EOF
# Flow batch pacing (default concurrency 10-12; never 1-at-a-time unless chaining)
CONCURRENCY=10
RPM=12
EOF
  made "${REL}project.conf"
fi

for s in make.py prompts.py risks.py; do
  if [[ ! -e "$VIDEO/scripts/$s" || $UPDATE == 1 ]]; then
    cp "$SKILL/scripts/$s" "$VIDEO/scripts/$s"
    chmod +x "$VIDEO/scripts/$s"
    echo "wrote   ${REL}scripts/$s"
  fi
done

mkdir -p "$VIDEO/spec"
if [[ ! -e "$VIDEO/spec/shots.py" ]]; then
  # sheets live in the client's assets/ (one level up from video-N, or here for a standalone ".")
  UP="../"; [[ "$VIDEO_NAME" == "." ]] && UP=""
  sed -e "s/^STYLE = \"pixar-3d\"/STYLE = \"$SPEC_STYLE\"/" -e "s|=\"assets/|=\"${UP}assets/|g" \
      "$SKILL/templates/shots.py" > "$VIDEO/spec/shots.py"
  made "${REL}spec/shots.py"
fi

cat <<EOF

Project: $ROOT
Video:   $VIDEO
Style:   $STYLE (references/styles/$STYLE.md$([[ "$STYLE" == "ai-singing" ]] && echo " + references/styles/$SPEC_STYLE.md"))
Run tools with:  $VIDEO/scripts/make.py status
Prompts from:    $VIDEO/spec/shots.py  ->  $VIDEO/scripts/prompts.py lint
EOF
