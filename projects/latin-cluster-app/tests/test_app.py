"""Unit tests & Latin sanity suite for the upgraded Latin Author Attribution app."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from app import _canonicalize_author, create_app
from config import Config
from preprocess import chunk_text, normalize_latin, normalize_latin_masked
from stylometry_model import StylometryBundle

MODEL_FILE = APP_DIR / "models" / "stylometry_bundle.joblib"


class FakeGeminiResponse:
    def __init__(self, text: str) -> None:
        self.text = text


class FakeGeminiModels:
    def __init__(self, response_text: str) -> None:
        self._text = response_text

    def generate_content(self, **kwargs):
        return FakeGeminiResponse(self._text)


class FakeGeminiClient:
    def __init__(self, response_text: str) -> None:
        self.models = FakeGeminiModels(response_text)


# --- 1. Preprocessing & Classical Latin Sanity Checks ---


def test_macron_and_uv_ij_invariance():
    macron_modern = "Ārma virumque canō, Trōiae quī prīmus ab ōrīs; sive judicium."
    plain_classical = "arma uirumque cano troiae qui primus ab oris siue iudicium"
    assert normalize_latin(macron_modern) == plain_classical


def test_function_words_preserved():
    text = "Atque ut sed enim tamen quidem cum sive vel non est."
    norm = normalize_latin(text)
    for fw in ("atque", "ut", "sed", "enim", "tamen", "quidem", "cum", "siue", "uel", "non", "est"):
        assert fw in norm.split()


def test_proper_noun_masking_preserves_sentence_starts():
    text = "Gallia est omnis divisa in partes tres, quarum unam incolunt Belgae. Caesar copias duxit."
    masked = normalize_latin_masked(text)
    assert masked.startswith("gallia ")
    assert "__proper__" in masked  # Belgae masked
    assert "caesar copias duxit" in masked  # Sentence-initial Caesar kept


def test_chunk_text_short_and_long():
    short = " ".join(["arma"] * 40)
    assert len(chunk_text(short)) == 1
    long_text = " ".join(f"w{i}" for i in range(130))
    chunks = chunk_text(long_text, window_words=50, stride_words=25)
    assert len(chunks) >= 4
    assert chunk_text("   ") == []


def test_canonicalize_author_virgil_spelling():
    assert _canonicalize_author("Virgil") == "Vergil"
    assert _canonicalize_author("  virgil. ") == "Vergil"
    assert _canonicalize_author("Cicero") == "Cicero"


# --- 2. Model & Flask API End-to-End Sanity Suite ---


@pytest.mark.skipif(not MODEL_FILE.exists(), reason="Trained stylometry_bundle.joblib not present")
class TestTrainedApp:
    @pytest.fixture(scope="class")
    @classmethod
    def bundle(cls) -> StylometryBundle:
        return StylometryBundle.load(str(MODEL_FILE))

    @pytest.fixture(scope="class")
    @classmethod
    def client(cls, bundle: StylometryBundle):
        fake_gemini = FakeGeminiClient(
            '{"predicted_author": "Vergil", "confidence": 0.99, "reasoning": "Opening of the Aeneid."}'
        )
        app = create_app(
            config_class=Config,
            stylometry_bundle=bundle,
            gemini_client=fake_gemini,
            init_gemini=False,
        )
        app.config["TESTING"] = True
        return app.test_client()

    def test_health_endpoint(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "ok"
        assert data["model_loaded"] is True
        assert sorted(data["authors"]) == [
            "Caesar",
            "Cicero",
            "Horace",
            "Livy",
            "Ovid",
            "Tacitus",
            "Vergil",
        ]

    def test_empty_and_malformed_inputs_return_400(self, client):
        assert client.post("/predict", json={}).status_code == 400
        assert client.post("/predict", json={"text": "   "}).status_code == 400
        assert client.post("/stylometry_predict", json={"text": ""}).status_code == 400

    def test_predict_schema_and_backward_compatibility(self, client):
        sample = (
            "Arma virumque cano, Troiae qui primus ab oris Italiam, fato profugus, "
            "Lavinaque venit litora, multum ille et terris iactatus et alto vi superum "
            "saevae memorem Iunonis ob iram; multa quoque et bello passus, dum conderet "
            "urbem inferretque deos Latio."
        )
        resp = client.post("/predict", json={"text": sample})
        assert resp.status_code == 200
        data = resp.get_json()
        assert "stylometry_prediction" in data
        assert "cluster_prediction" in data
        assert "gemini_prediction" in data

        stylo = data["stylometry_prediction"]
        assert stylo["predicted_author"] == "Vergil"
        assert 0.0 <= stylo["confidence"] <= 1.0
        assert abs(sum(stylo["author_probabilities"].values()) - 1.0) < 0.02
        assert len(stylo["author_similarities"]) == 7
        assert data["gemini_prediction"]["predicted_author"] == "Vergil"

    def test_macron_and_uv_invariance_end_to_end(self, bundle: StylometryBundle):
        modern = (
            "Gallia est omnis divisa in partes tres, quarum unam incolunt Belgae, "
            "aliam Aquitani, tertiam qui ipsorum lingua Celtae, nostra Galli appellantur. "
            "Hi omnes lingua, institutis, legibus inter se differunt."
        )
        classical_macron = (
            "Gallia est omnis dīuīsa in partēs trēs, quārum ūnam incolunt Belgae, "
            "aliam Aquītānī, tertiam quī ipsōrum linguā Celtae, nostrā Gallī appellantur. "
            "Hī omnēs linguā, īnstitūtīs, lēgibus inter sē differunt."
        )
        r1 = bundle.predict(modern)
        r2 = bundle.predict(classical_macron)
        assert r1["predicted_author"] == "Caesar"
        assert r2["predicted_author"] == "Caesar"
        assert r1["confidence"] == pytest.approx(r2["confidence"], abs=1e-4)

    @pytest.mark.parametrize(
        "expected_author,passage",
        [
            (
                "Cicero",
                "Quo usque tandem abutere, Catilina, patientia nostra? Quam diu etiam furor "
                "iste tuus nos eludet? Quem ad finem sese effrenata iactabit audacia? Nihilne "
                "te nocturnum praesidium Palati, nihil urbis vigiliae, nihil timor populi, "
                "nihil concursus bonorum omnium, nihil hic munitissimus habendi senatus locus moverunt?",
            ),
            (
                "Caesar",
                "Caesar cum in citeriore Gallia esset, ita uti supra demonstravimus, crebri ad eum "
                "rumores afferebantur litterisque item Labieni certior fiebat omnes Belgas, quam "
                "tertiam esse Galliae partem dixeramus, contra populum Romanum coniurare obsidesque "
                "inter se dare.",
            ),
            (
                "Livy",
                "Facturusne operae pretium sim si a primordio urbis res populi Romani perscripserim "
                "nec satis scio nec, si sciam, dicere ausim, quippe qui cum veterem tum volgatam "
                "esse rem videam, dum novi semper scriptores aut in rebus certius aliquid allaturos "
                "se aut scribendi arte rudem vetustatem superaturos credunt.",
            ),
            (
                "Tacitus",
                "Urbem Romam a principio reges habuere; libertatem et consulatum L. Brutus instituit. "
                "Dictaturae ad tempus sumebantur; neque decemviralis potestas ultra biennium, neque "
                "tribunorum militum consulare ius diu valuit. Non Cinnae, non Sullae longa dominatio; "
                "et Pompei Crassique potentia cito in Caesarem, Lepidi atque Antonii arma in Augustum "
                "cessere, qui cuncta discordiis civilibus fessa nomine principis sub imperium accepit.",
            ),
            (
                "Ovid",
                "In nova fert animus mutatas dicere formas corpora; di, coeptis nam vos mutastis "
                "et illas adspirate meis primaque ab origine mundi ad mea perpetuum deducite "
                "tempora carmen.",
            ),
            (
                "Horace",
                "Tu ne quaesieris, scire nefas, quem mihi, quem tibi finem di dederint, Leuconoe, "
                "nec Babylonios temptaris numeros. Ut melius, quidquid erit, pati. Seu pluris "
                "hiemes seu tribuit Iuppiter ultimam, quae nunc oppositis debilitat pumicibus mare "
                "Tyrrhenum, sapias, vina liques et spatio brevi spem longam reseces.",
            ),
        ],
    )
    def test_canonical_classical_passages(self, bundle: StylometryBundle, expected_author: str, passage: str):
        res = bundle.predict(passage)
        assert res["predicted_author"] == expected_author, (
            f"Expected {expected_author}, got {res['predicted_author']} "
            f"(probs={res['author_probabilities']})"
        )
        assert res["is_likely_unknown"] is False

    def test_medieval_out_of_distribution_flags_unknown(self, bundle: StylometryBundle):
        aquinas = (
            "Videtur quod Deus non sit. Quia si unum contrariorum fuerit infinitum, totaliter "
            "destruetur aliud. Sed hoc intelligitur in hoc nomine Deus, scilicet quod sit quoddam "
            "bonum infinitum. Si ergo Deus esset, nullum malum inveniretur. Invenitur autem malum "
            "in mundo. Ergo Deus non est."
        )
        res = bundle.predict(aquinas)
        assert res["is_likely_unknown"] is True
