from dashboard.ddragon import build_champion_index, lookup, splash

CHAMPION_JSON = {
    "version": "15.24.1",
    "data": {
        "MonkeyKing": {"id": "MonkeyKing", "name": "Wukong", "image": {"full": "MonkeyKing.png"}},
        "Fiddlesticks": {"id": "Fiddlesticks", "name": "Fiddlesticks", "image": {"full": "Fiddlesticks.png"}},
        "Velkoz": {"id": "Velkoz", "name": "Vel'Koz", "image": {"full": "Velkoz.png"}},
    },
}


def test_internal_id_maps_to_display_name_and_icon():
    index = build_champion_index(CHAMPION_JSON)
    name, icon = lookup(index, "MonkeyKing")
    assert name == "Wukong"
    assert icon.endswith("/cdn/15.24.1/img/champion/MonkeyKing.png")


def test_lookup_is_case_insensitive():
    # match-v5 says "FiddleSticks", Data Dragon says "Fiddlesticks"
    index = build_champion_index(CHAMPION_JSON)
    assert lookup(index, "FiddleSticks")[0] == "Fiddlesticks"


def test_unknown_champion_falls_back_to_raw_id():
    name, icon = lookup({}, "BrandNewChamp")
    assert name == "BrandNewChamp"
    assert icon is None


def test_splash_uses_data_dragon_id():
    index = build_champion_index(CHAMPION_JSON)
    assert splash(index, "MonkeyKing").endswith("/cdn/img/champion/splash/MonkeyKing_0.jpg")
    assert splash(index, "Unknown") is None
