from rag_api.retrievers.fts import or_query


def test_words_are_joined_with_or():
    assert or_query("How many points does journal reading earn?") == "How or many or points or does or journal or reading or earn"


def test_single_word_is_unchanged():
    assert or_query("wombatquill") == "wombatquill"


def test_quotes_minus_and_a_literal_or_are_dropped():
    assert or_query('"journal reading" -lecture or points') == "journal or reading or lecture or points"


def test_punctuation_only_gives_an_empty_query():
    assert or_query("?!") == ""
