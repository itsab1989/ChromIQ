"""Three translations of the texts about missing pages, as the second review
corrected them: "margins" in Russian and Ukrainian, the brackets in Japanese."""
import json
from pathlib import Path

import pytest

I18N = Path(__file__).resolve().parents[1] / "data" / "i18n"


@pytest.mark.parametrize("code, right, wrong", [
    ("ru", "но размер патчей и поля могут отличаться от первого отпечатка",
     "размер патчей и отступы могут"),
    ("uk", "але розмір патчів і поля можуть відрізнятися від першого відбитка",
     "розмір патчів і відступи можуть"),
    ("ja", "チャートファイル（.ti2）の隣にページ画像がありません。",
     "チャートファイル (.ti2) の隣にページ画像"),
])
def test_the_corrected_words_are_there(code, right, wrong):
    texts = json.loads((I18N / f"{code}.json").read_text(encoding="utf-8"))
    texts = [t for t in texts.values() if isinstance(t, str)]
    assert sum(right in t for t in texts) == 1
    assert not any(wrong in t for t in texts)
