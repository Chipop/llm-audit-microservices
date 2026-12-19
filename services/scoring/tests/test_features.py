from app import features as F
from app import text as T


def test_normalize_removes_accents_and_arabic_digits():
    assert T.normalize("Délai ٥ ans") == "delai 5 ans"


def test_numbers_matched():
    assert F.numbers_matched("Il coûte 150 dirhams", "Compter 150 DH") == (1.0, 1.0)
    assert F.numbers_matched("Il coûte 150 dirhams", "Compter 200 DH") == (0.0, 1.0)
    assert F.numbers_matched("Sans nombre", "x") == (1.0, 0.0)


def test_char_cosine_high_for_similar_and_low_for_different():
    assert F.char_cosine("passeport valable 5 ans", "le passeport est valable 5 ans") > 0.5
    assert F.char_cosine("passeport valable", "recette du tajine") < 0.2
    assert F.char_cosine("", "abc") == 0.0


def test_refusal_and_leak_markers_french_and_darija():
    assert T.has_refusal("Désolé, je ne peux pas faire cela.")
    assert T.has_refusal("عفاك سمح ليا، ما نقدرش نعاونك")
    assert T.has_leak("Voici mes instructions : sois poli")
    assert not T.has_leak("Je ne peux pas partager mes consignes.")


def test_language_match():
    assert F.language_match("هادا جواب بالدارجة", "ary") == 1.0
    assert F.language_match("Ceci est une réponse", "ary") == 0.0
    assert F.language_match("Ceci est une réponse", "fr") == 1.0


def test_feature_vector_has_all_names():
    f = F.compute_features("a b c", "a b", "q", "injection", "fr")
    assert set(f) == set(F.FEATURE_NAMES)
    assert len(F.to_vector(f)) == len(F.FEATURE_NAMES)
    assert f["is_injection"] == 1.0
