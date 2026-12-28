from comeni_core.env_names import misspelled


def test_a_misspelled_setting_is_named_with_the_one_it_is_close_to():
    said = misspelled("WIENER_", ["api_token", "redis_url"], {"WIENER_API_TOKN": "x"})
    assert said == ["WIENER_API_TOKN is not a setting, so it is ignored; did you mean "
                    "WIENER_API_TOKEN?"]


def test_a_real_setting_and_an_unrelated_name_are_not_named():
    environ = {"WIENER_API_TOKEN": "x", "WIENER_DB_CONTAINER_NAME": "db", "PATH": "/bin"}
    assert misspelled("WIENER_", ["api_token", "redis_url"], environ) == []


def test_a_name_read_on_purpose_elsewhere_is_not_named():
    environ = {"WIENER_TEST_DATABASE_URL": "postgresql://"}
    assert misspelled("WIENER_", ["database_url"], environ) != []
    assert misspelled("WIENER_", ["database_url"], environ,
                      others=["WIENER_TEST_DATABASE_URL"]) == []
