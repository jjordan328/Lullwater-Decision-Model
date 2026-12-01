"""Sanity tests for the parameter table validator.

The numbers in these test rows are arbitrary, for checking code only. They are not parameters.
"""

import pandas as pd

from lullwater.params import (
    PARAM_COLUMNS,
    PARAMS_PATH,
    blank_value_ids,
    load_intervention_ids,
    load_parameters,
    placeholder_ids,
    validate_parameters,
)


def make_row(**overrides) -> dict:
    row = {
        "param_id": "TEST_A",
        "description": "test parameter",
        "intervention_id": "I1",
        "habitat_type": None,
        "unit": "fraction",
        "low": 1.0,
        "mid": 2.0,
        "high": 3.0,
        "source": "unit test",
        "source_type": "literature",
        "verified_by": None,
        "date_added": "2026-10-29",
        "notes": None,
    }
    row.update(overrides)
    return row


def table(*rows) -> pd.DataFrame:
    return pd.DataFrame(list(rows), columns=PARAM_COLUMNS)


def test_real_parameters_file_is_valid():
    assert validate_parameters(load_parameters(PARAMS_PATH)) == []


def test_interventions_file_has_draft_ids():
    assert load_intervention_ids() == {"I0", "I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9"}


def test_valid_row_passes():
    assert validate_parameters(table(make_row())) == []


def test_wrong_columns_caught():
    df = table(make_row()).drop(columns=["notes"])
    assert any("columns must be exactly" in p for p in validate_parameters(df))


def test_blank_source_caught():
    assert any("source is blank" in p for p in validate_parameters(table(make_row(source=None))))


def test_bad_source_type_caught():
    assert any("source_type" in p for p in validate_parameters(table(make_row(source_type="vibes"))))


def test_low_mid_high_order_caught():
    problems = validate_parameters(table(make_row(low=3.0, mid=2.0, high=1.0)))
    assert any("low <= mid <= high" in p for p in problems)


def test_partially_blank_values_caught():
    problems = validate_parameters(table(make_row(high=None)))
    assert any("must all be filled in" in p for p in problems)


def test_blank_values_only_allowed_for_placeholders():
    sourced = table(make_row(low=None, mid=None, high=None))
    placeholder = table(make_row(low=None, mid=None, high=None, source_type="placeholder", source="needed"))
    assert any("only placeholder rows" in p for p in validate_parameters(sourced))
    assert validate_parameters(placeholder) == []


def test_unknown_intervention_caught():
    assert any("intervention_id" in p for p in validate_parameters(table(make_row(intervention_id="I99"))))


def test_added_intervention_accepted():
    # Adding a row to interventions.csv (simulated here) makes the new ID valid.
    df = table(make_row(intervention_id="I10"))
    assert validate_parameters(df, intervention_ids=load_intervention_ids() | {"I10"}) == []


def test_unknown_habitat_type_caught():
    assert any("habitat_type" in p for p in validate_parameters(table(make_row(habitat_type="prairie"))))


def test_known_habitat_type_accepted():
    assert validate_parameters(table(make_row(habitat_type="floodplain_forest"))) == []


def test_bad_date_caught():
    assert any("date_added" in p for p in validate_parameters(table(make_row(date_added="10/29/2026"))))


def test_duplicate_param_id_caught():
    assert any("duplicate param_id" in p for p in validate_parameters(table(make_row(), make_row())))


def test_placeholder_ids_listed():
    df = table(make_row(), make_row(param_id="TEST_B", source_type="placeholder"))
    assert placeholder_ids(df) == ["TEST_B"]


def test_blank_value_ids_listed():
    df = table(make_row(), make_row(param_id="TEST_B", source_type="placeholder", low=None, mid=None, high=None))
    assert blank_value_ids(df) == ["TEST_B"]
