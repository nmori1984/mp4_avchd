#!/bin/bash
# 構文チェック + ruff + shellcheck。ruff / shellcheck が PATH に無ければ uv (uvx) 経由で使う。
#   どちらも無い場合: uv tool install ruff / uv tool install shellcheck-py  (または pip install ruff shellcheck-py)
cd "$(dirname "$0")/.." || exit 1
fail=0

for f in *.sh tests/*.sh; do bash -n "$f" || fail=1; done
python -m py_compile build_avchd.py tests/solfege_check.py || fail=1

tool() { # コマンド名 [uvx のパッケージ名]
  if command -v "$1" >/dev/null 2>&1; then echo "$1"
  elif command -v uvx >/dev/null 2>&1; then echo "uvx --from ${2:-$1} $1"
  fi
}
ruff=$(tool ruff)
if [ -n "$ruff" ]; then $ruff check . || fail=1; else echo "ruff が見つかりません (uv tool install ruff)" >&2; fail=1; fi
sc=$(tool shellcheck shellcheck-py)
if [ -n "$sc" ]; then $sc -S warning -x ./*.sh tests/*.sh || fail=1; else echo "shellcheck が見つかりません (uv tool install shellcheck-py)" >&2; fail=1; fi

[ $fail = 0 ] && echo "lint OK"
exit $fail
