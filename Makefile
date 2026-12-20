# make lint     構文チェック + ruff (Python) + shellcheck (シェル)
# make test     ダミー動画での通し確認 (smoke) + ド・レ・ミ20クリップの測定 (solfege)。約2分。実データ・実機は不要
# make regress  再生OK済みの出力と、従来方式でバイト比較 (メンテナ向け。T30 と CHILD にデータの場所を指定)
SHELL := bash

.PHONY: help lint test regress

help:
	@echo "make lint | make test | make regress"

lint:
	bash tests/lint.sh

test:
	bash tests/run_tests.sh

regress:
	bash tests/regress.sh
