import pytest

import app.bootstrap
from app.core.config import Settings
from evals import retrieval


class WordEmbeddings:
    """Texts are similar when they share one of these words."""

    model_name = "words"
    dimensions = 3

    def embed_document(self, text):
        return self.embed_query(text)

    def embed_query(self, text):
        found = [float(word in text.lower()) for word in ("river", "bakery")]
        return [*found, 0.1]


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "River_Watch.md").write_text("Alerts when the river grows")
    (vault / "Shop.md").write_text("A bakery with online orders")
    settings = Settings(_env_file=None, vault_dir=vault, data_dir=tmp_path / "data")
    monkeypatch.setattr(retrieval, "get_settings", lambda: settings)
    monkeypatch.setattr(app.bootstrap, "build_embeddings", lambda _: WordEmbeddings())
    questions = tmp_path / "questions.yaml"
    monkeypatch.setattr("sys.argv", ["retrieval", str(questions)])

    def run_with(text):
        questions.write_text(text)
        retrieval.main()
        return capsys.readouterr().out

    run_with.vault = vault
    return run_with


def test_reports_hits_noise_and_unknown_notes(run):
    output = run(
        "- {q: 'How do I follow the river?', lang: en, note: river_watch}\n"
        "- {q: 'Donde vendo pan de bakery?', lang: es, note: River_Watch}\n"
        "- {q: 'Quantum computing?', lang: en, none: true}\n"
        "- {q: 'Something', lang: en, note: Rivr_Watch}\n"
        "- {q: 'Another', lang: en, note: '?'}\n"
    )
    assert "3 of 5 questions ready" in output
    assert "no note 'Rivr_Watch' (similar: River_Watch" in output
    assert "Question 5: has no expected note" in output
    assert "first  50%" in output
    assert "noise 0/1" in output


def test_stops_when_the_vault_contains_the_questions(run):
    (run.vault / "Answers.md").write_text("How do I follow the river? You watch it.")
    with pytest.raises(SystemExit, match="Answers.md"):
        run("- {q: 'How do I follow the river?', lang: en, note: River_Watch}\n")
