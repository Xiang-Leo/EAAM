"""Normalize sample dates without treating conventional BP as calibrated years."""
import re


def date_fields(raw, stated_mean=None, basis=None):
    """Return typed estimates; BP ranges use the workbook's nearest-integer midpoint."""
    raw = '' if raw is None else str(raw).strip()
    value = re.sub(r'\s+', '', raw.upper()).replace('–', '-').replace('—', '-').replace('+/-', '±')
    match = re.fullmatch(r'(\d+)(?:(-|±)(\d+))?(CALBP|BP|BCE|BC|AD|CE)', value)
    result = dict(date_raw=raw or None, date_basis=basis, estimated_year_bp=None,
                  older_bp=None, younger_bp=None, error_bp=None)
    if match:
        start, operator, end, unit = match.groups()
        calendar = unit in ('BC', 'BCE', 'CE', 'AD')
        def to_bp(year):
            if unit in ('BC', 'BCE'):
                return 1950 + int(year)
            if unit in ('CE', 'AD'):
                return 1950 - int(year)
            return int(year)
        point = to_bp(start)
        if operator == '-':
            older, younger = sorted([point, to_bp(end)], reverse=True)
            result.update(older_bp=older, younger_bp=younger)
            point = (older + younger + 1) // 2
        elif operator == '±':
            result['error_bp'] = int(end)
        result.update(estimated_year_bp=point, date_basis=basis or (
            'Calendar chronology' if calendar else 'Calibrated BP' if unit == 'CALBP' else 'Reported BP'))
    if stated_mean is not None and str(stated_mean).strip():
        stated = re.fullmatch(r'(-?\d+)(?:\s*(?:±|\+/-)\s*(\d+))?\s*(?:cal\s*)?(?:BP)?',
                              str(stated_mean).strip(), re.I)
        if not stated:
            raise ValueError(f'Invalid BP estimate: {stated_mean}')
        mean = int(stated[1])
        if match and result['estimated_year_bp'] != mean:
            raise ValueError(f'BP estimate {mean} disagrees with {raw}')
        if stated[2] and match and result['error_bp'] != int(stated[2]):
            raise ValueError(f'BP uncertainty disagrees with {raw}')
        result['estimated_year_bp'] = mean
        if stated[2]:
            result['error_bp'] = int(stated[2])
    return result


def import_date_fields(row):
    """Accept workbook headers and a normalized metadata CSV from the sample API."""
    def text(key):
        value = row.get(key)
        return '' if value is None else str(value).strip()

    raw = text('date_raw') or text('estimated_year')
    mean = text('estimated_year_bp') or text('estimated_year_BP(~1950)')
    fields = date_fields(raw, mean, text('date_basis') or None)
    for key in ('older_bp', 'younger_bp', 'error_bp'):
        if text(key):
            supplied = int(text(key))
            if fields[key] is not None and supplied != fields[key]:
                raise ValueError(f'{key} disagrees with the date range or uncertainty')
            fields[key] = supplied
    if fields['older_bp'] is not None and fields['younger_bp'] is not None:
        if fields['older_bp'] < fields['younger_bp']:
            raise ValueError('Older BP endpoint must be at least the younger endpoint')
    if fields['error_bp'] is not None and fields['error_bp'] < 0:
        raise ValueError('BP uncertainty must be nonnegative')
    return fields
