# Python のパッケージ管理は uv (https://docs.astral.sh/uv/)。依存は pyproject.toml の dev グループ、固定は uv.lock。
#
# make install/uv  uv を入れる (winget。入れたらターミナルを開き直す)
# make run     mp4 を AVCHD に変換する (INPUT=00.orig WORKDIR=work OUTPUT=03.avchd。例: make run INPUT=D:/videos/mp4 OUTPUT=D:/out)
# make setup    環境構築: tsMuxeR 2.7.0 を tools/ に取得し (変換に必要)、uv sync で ruff / pytest / numpy を .venv に入れる (テストと lint 用)
# make lint     構文チェック + ruff
# make test     pytest: 単体テスト + smoke (ダミー動画の通し確認) + solfege (ド・レ・ミ 20 クリップの測定)。約2分。実機は不要
# make regress  再生OK済みの出力と、従来方式でバイト比較 (メンテナ向け。T30 と CHILD にデータの場所を指定)
# どのレシピも uv か python を呼ぶだけで、シェルの機能は使わない (cmd.exe でも動く)

.PHONY: help install/uv setup run lint test regress

help:
	@echo make install/uv / make setup / make run / make lint / make test / make regress

install/uv:
	winget install --id astral-sh.uv -e

setup:
	python -c "import shutil, sys; shutil.which('uv') or sys.exit('uv not found. Run make install/uv, reopen the terminal, then run make setup again.')"
	python setup_tools.py
	uv sync

INPUT ?= 00.orig
WORKDIR ?= work
OUTPUT ?= 03.avchd

run:
	uv run python convert.py -i "$(INPUT)" -w "$(WORKDIR)" -o "$(OUTPUT)"

lint:
	uv run python tests/lint.py

test:
	uv run pytest

regress:
	uv run pytest tests/test_regress.py -v
