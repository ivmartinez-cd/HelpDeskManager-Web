import re


def parse_fecha_es(s: str) -> str | None:
    """DD/MM/YYYY (o D/M/YY) -> YYYY-MM-DD, o None si no matchea."""
    if not s:
        return None
    m = re.match(r"\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})", s.strip())
    if not m:
        return None
    d, mth, y = m.groups()
    if len(y) == 2:
        y = "20" + y
    try:
        return f"{int(y):04d}-{int(mth):02d}-{int(d):02d}"
    except ValueError:
        return None
