# make lint     構文チェック + ruff
# make test     ダミー動画での通し確認 (単体テスト + smoke + solfege)。約2分。実データ・実機は不要
# make regress  再生OK済みの出力と、従来方式でバイト比較 (メンテナ向け。T30 と CHILD にデータの場所を指定)
# どのレシピも python を呼ぶだけで、シェルの機能は使わない (cmd.exe でも動く)

.PHONY: help lint test regress

help:
	@echo make lint / make test / make regress

lint:
	python tests/lint.py

test:
	python tests/run_tests.py

regress:
	python tests/regress.py
