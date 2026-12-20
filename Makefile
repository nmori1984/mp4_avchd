# make lint     構文チェック + ruff
# make test     pytest: 単体テスト + smoke (ダミー動画の通し確認) + solfege (ド・レ・ミ 20 クリップの測定)。約2分。実機は不要
# make regress  再生OK済みの出力と、従来方式でバイト比較 (メンテナ向け。T30 と CHILD にデータの場所を指定)
# どのレシピも python を呼ぶだけで、シェルの機能は使わない (cmd.exe でも動く)

.PHONY: help lint test regress

help:
	@echo make lint / make test / make regress

lint:
	python tests/lint.py

test:
	python -m pytest

regress:
	python -m pytest tests/test_regress.py -v
