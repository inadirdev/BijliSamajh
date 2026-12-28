from services import bijli_llm as ai
import pytest


def sample():
    return [{"id":1, "billing_month":"2026-02", "reported_units": 100, "billing_days":20,
             "payable_amount":580, "charges":{"energy":"500", "tax":"80"}, "name":"private"},
            {"id":2, "billing_month":"2026-03", "payable_amount":780,
             "registers":{"peak":50,"offpeak":120,"exported":80}}]


@pytest.mark.parametrize("question,expected", [
    ("Mera bill kitna hai?", "Adaigi"), ("میرا بل کتنا ہے؟", "واجب الادا"), ("How much?", "Payable")])
def test_localized_summary(question, expected):
    text, llm, source = ai.explain(question, sample(), 1, "auto", False)
    assert source == 1 and not llm and expected in text
    assert "580" in text and "780" not in text and "private" not in text


def test_private_scoped_facts(monkeypatch):
    monkeypatch.setattr(ai, "available", lambda: True)
    def generate(question, lang, facts):
        assert facts["grid_imports"] == 170
        assert "private" not in str(facts) and "580" not in str(facts)
        return "solar"
    monkeypatch.setattr(ai, "generate", generate)
    text, used, source = ai.explain("solar", sample(), None, "en", True)
    assert used and source == 2 and "Exports are energy" in text
    with pytest.raises(ValueError):
        ai.explain("bill", sample(), 99, "en", True)


def test_reject_unverified_numbers(monkeypatch):
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "complete", lambda *args: "You owe 99888.")
    text, used, _ = ai.explain("Save power", sample(), 1, "en", True)
    assert not used and "99888" not in text and "4.5 kWh" in text
