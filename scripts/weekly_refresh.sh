#!/usr/bin/env bash
# 주간 갱신 한 번에: GenRank API v2 로 새 측정 주 수집 → 스냅샷 → OG → 테스트 → 정적 폴백.
#   GENRANK_API_KEY=... bash scripts/weekly_refresh.sh
# 키는 환경변수로만 넘긴다(저장소·화면에 쓰지 않음).
set -euo pipefail
cd "$(dirname "$0")/.."
: "${GENRANK_API_KEY:?GENRANK_API_KEY 환경변수가 필요합니다. (GenRank.com/api-key에서 발급)}"

python3 scripts/fetch_genrank_api.py "$@"
python3 scripts/build_snapshot.py
python3 scripts/generate_og.py
python3 -m pytest -q
python3 scripts/export_static.py
echo
echo "갱신 완료 — 바뀐 파일(data/raw/*.tsv, data/raw/last_fetch.json, data/snapshot.json, genrank_daegu/static/og/, dist/)을 확인하고 커밋·배포하세요."
