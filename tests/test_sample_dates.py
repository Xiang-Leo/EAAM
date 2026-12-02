import pytest
from app.sample_dates import date_fields, import_date_fields


def test_half_up_and_bc_reference():
    fields = date_fields('1100–771 BC', '2886 BP')
    assert (fields['older_bp'], fields['younger_bp'], fields['estimated_year_bp']) == (3050, 2721, 2886)
    assert date_fields('990-671 BP')['estimated_year_bp'] == 831
    assert date_fields('4100-4400 BP')['older_bp'] == 4400


def test_uncertainty_is_not_a_second_endpoint():
    fields = date_fields('2470±30 cal BP', '2470+/-30BP')
    assert (fields['estimated_year_bp'], fields['error_bp'], fields['older_bp']) == (2470, 30, None)
    assert fields['date_basis'] == 'Calibrated BP'
    assert date_fields('M224: direct date unverified')['estimated_year_bp'] is None


def test_csv_round_trip_and_inconsistent_mean():
    fields = date_fields('3680+/-20BP')
    assert import_date_fields(fields) == fields
    with pytest.raises(ValueError):
        date_fields('982-904 BP', '942 BP')

def test_zero_bp_is_valid():
    assert import_date_fields({'estimated_year_bp': 0})['estimated_year_bp'] == 0
