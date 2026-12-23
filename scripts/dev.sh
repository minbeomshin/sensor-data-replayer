#!/usr/bin/env bash
# e2e 테스트(tests/test_client)를 테스트용 설정으로 돌린다. 앱 4개는 테스트마다 fixture가 띄우고 내린다.
# Redis는 미리 띄워 둔다(README "로컬 테스트"). 인자는 pytest에 그대로 넘긴다.
set -euo pipefail
cd "$(dirname "$0")/.."

export REPLAYER_CONFIG_PATH="${REPLAYER_CONFIG_PATH:-conf/application.test.conf}"
uv run pytest tests/test_client "$@"
