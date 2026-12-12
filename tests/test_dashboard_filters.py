from dashboard.filters import build_where, patch_sort_key


def test_no_filters_means_everything():
    where, params = build_where()
    assert where == "TRUE"
    assert params == []


def test_all_filters_combine_with_and():
    where, params = build_where(["15.24"], ["MIDDLE", "TOP"], "Grandmaster")
    assert where.count(" AND ") == 3
    assert params == [["15.24"], ["MIDDLE", "TOP"], "GRANDMASTER"]


def test_patch_sorting_is_numeric():
    patches = ["15.10", "15.9", "14.24"]
    assert sorted(patches, key=patch_sort_key) == ["14.24", "15.9", "15.10"]
