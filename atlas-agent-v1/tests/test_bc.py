"""British Columbia (BCER): the province registry, the BCER source and BC downstream."""


def test_code_province_tells_the_three_apart():
    from backend.provinces import code_province, PROVINCES
    assert [code_province(c) for c in ("0HE9", "00026", "BC00010", "A5D4")] == ["AB", "SK", "BC", "AB"]
    assert list(PROVINCES) == ["AB", "SK", "BC"]
