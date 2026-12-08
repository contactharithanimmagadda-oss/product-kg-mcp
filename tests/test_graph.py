from product_kg.graph import ProductKnowledge

kg = ProductKnowledge()


def test_category_includes_subclasses():
    names = {p["name"] for p in kg.find_products("Pump")}
    assert names == {"AquaLine 200", "AquaLine 300", "DeepSub 50"}


def test_motor_is_not_a_pump():
    assert {p["name"] for p in kg.find_products("Motor")} == {"Drive M4"}


def test_article_has_source_and_page():
    [rec] = kg.get_article("AL-200-04")
    assert rec["rated_power_kw"] == 2.2
    assert rec["source"] == "Product catalogue 2024 (PDF)"
    assert rec["page"] == 12


def test_conflict_is_detected():
    conflicts = kg.find_conflicts()
    assert [c["article_number"] for c in conflicts] == ["AL-300-04"]
    powers = {conflicts[0]["statement_a"]["rated_power_kw"],
              conflicts[0]["statement_b"]["rated_power_kw"]}
    assert powers == {4.0, 5.5}


def test_no_conflict_for_clean_article():
    assert kg.find_conflicts("AL-200-04") == []


def test_compatible():
    res = kg.check_compatibility("AL-200-04", "CoolingUnitA")
    assert res["result"] == "compatible"
    assert res["evidence"][0]["voltage_ok"] and res["evidence"][0]["power_ok"]


def test_not_compatible_wrong_voltage():
    res = kg.check_compatibility("AL-200-23", "CoolingUnitA")
    assert res["result"] == "not_compatible"
    assert res["evidence"][0]["voltage_ok"] is False


def test_conflicting_sources_give_unclear_not_a_guess():
    # Pump station C allows 5.0 kW: the 2024 record (4.0 kW) fits,
    # the 2025 record (5.5 kW) does not -> the system must not guess.
    res = kg.check_compatibility("AL-300-04", "PumpStationC")
    assert res["result"] == "unclear_conflicting_sources"
    assert len(res["evidence"]) == 2


def test_conflict_irrelevant_when_both_sources_agree_on_verdict():
    # Both 4.0 and 5.5 kW are above Cooling unit A's 3.0 kW limit.
    res = kg.check_compatibility("AL-300-04", "CoolingUnitA")
    assert res["result"] == "not_compatible"


def test_unknown_inputs():
    assert kg.check_compatibility("XX-1", "CoolingUnitA")["result"] == "unknown_article"
    assert kg.check_compatibility("AL-200-04", "Nope")["result"] == "unknown_machine"
