"""Declared availability methods for real flows: start timestamp under explicit rules.

Every function here is pure. The audit uses them to *verify* declared assumptions against
100% of the flows; the preparation uses the same functions to *produce* ranks. Nothing in
this module reads files or decides that an assumption is true: an assumption that the bytes
contradict surfaces as a MethodError with a stable code.

Two real methods coexist (feature 005): the CICIDS2017 one (12-hour clock without AM/PM,
declared fixed offset, ranks in whole seconds) and the corrected CSE-CIC-IDS2018 one
(24-hour UTC clock with microseconds, ranks in microseconds). A rank unit is declared by the
evidence and every consumer scales `segment_seconds` and spans through `units_per_second`.
"""

import re
from datetime import UTC, datetime, timedelta, timezone

from ids_experiment.errors import ExitCode, ExperimentError

METHOD_ID = "cicids2017_start_timestamp_v1"
UTC_START_TIMESTAMP_METHOD = "cicids2018_utc_start_timestamp_v1"
REAL_METHOD_IDS = (METHOD_ID, UTC_START_TIMESTAMP_METHOD)
METHOD_VERSION = "1"
SUPPORTED_CLOCK = "12h_no_ampm"
UTC_CLOCK = "24h"
RESOLUTIONS = ("minute", "second", "microsecond")
# Rank units a temporal evidence may declare; the value converts seconds into rank units.
UNITS_PER_SECOND = {"seconds_since_epoch": 1, "microseconds_since_epoch": 1_000_000}
_OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")
_CLOCK_TIME = re.compile(r"^(\d{2}):(\d{2})$")


class MethodError(ExperimentError):
    def __init__(self, code, message):
        super().__init__(code, message, ExitCode.DATA)


def _rule(rule):
    if (
        not isinstance(rule, dict)
        or rule.get("clock") != SUPPORTED_CLOCK
        or set(rule) != {"clock", "add_12h_when_hour_between"}
    ):
        raise MethodError("UNSUPPORTED_HOUR_RULE", "Only the declared 12-hour rule is supported")
    bounds = rule["add_12h_when_hour_between"]
    if (
        not isinstance(bounds, list)
        or len(bounds) != 2
        or any(type(b) is not int for b in bounds)
        or not 1 <= bounds[0] <= bounds[1] <= 11
    ):
        raise MethodError("UNSUPPORTED_HOUR_RULE", "12-hour rule bounds must be within 1..11")
    return bounds[0], bounds[1]


def parse_local_start(value, formats, rule):
    """Parse a raw timestamp with a declared format, then apply the declared 12-hour rule.

    Raw hours must be 1..12 (a 12-hour clock without AM/PM). Hours within the declared
    afternoon band gain 12 hours; every other hour stays as written. The result is a naive
    local datetime; the offset is applied separately by `availability_rank`.
    """
    low, high = _rule(rule)
    if not isinstance(formats, list) or not formats or not all(isinstance(f, str) for f in formats):
        raise MethodError("TIMESTAMP_PARSE_FAILED", "Declared timestamp formats are invalid")
    text = value.strip() if isinstance(value, str) else ""
    parsed = None
    for pattern in formats:
        try:
            parsed = datetime.strptime(text, pattern)
            break
        except ValueError:
            continue
    if parsed is None:
        raise MethodError("TIMESTAMP_PARSE_FAILED", "Timestamp does not match a declared format")
    if not 1 <= parsed.hour <= 12:
        raise MethodError(
            "RAW_HOUR_OUT_OF_12H_CLOCK", "Raw hour is outside the declared 12-hour clock"
        )
    if low <= parsed.hour <= high:
        parsed += timedelta(hours=12)
    return parsed


def _offset(text):
    match = _OFFSET.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        raise MethodError("INCOMPARABLE_CLOCKS", "Timezone must be a fixed ±HH:MM offset")
    sign, hours, minutes = match.groups()
    if int(hours) > 23 or int(minutes) > 59:
        raise MethodError("INCOMPARABLE_CLOCKS", "Timezone offset is out of range")
    delta = timedelta(hours=int(hours), minutes=int(minutes))
    return timezone(delta if sign == "+" else -delta)


def availability_rank(local_start, offset):
    """Global rank: whole seconds since the epoch of the local start under the fixed offset."""
    if not isinstance(local_start, datetime) or local_start.tzinfo is not None:
        raise MethodError("TIMESTAMP_PARSE_FAILED", "Rank requires a naive local datetime")
    aware = local_start.replace(tzinfo=_offset(offset))
    return int(aware.timestamp())


def observed_resolution(local_starts):
    """Finest resolution any value carries: `microsecond`, `second` or `minute`.

    Empty input is an error. The 2017 files never carry microseconds, so their observed
    resolution is unchanged by the finer level (feature 005).
    """
    seen, finest = False, "minute"
    for value in local_starts:
        seen = True
        if value.microsecond != 0:
            return "microsecond"
        if value.second != 0:
            finest = "second"
    if not seen:
        raise MethodError("RESOLUTION_MISMATCH", "No timestamps to observe a resolution")
    return finest


def parse_utc_start(value, formats):
    """Parse a 24-hour UTC timestamp with a declared format; microseconds are optional.

    No hour rule applies: the corrected CSE-CIC-IDS2018 exporter writes wall-clock UTC. The
    result is a naive datetime that `availability_rank_micro` interprets as UTC.
    """
    if not isinstance(formats, list) or not formats or not all(isinstance(f, str) for f in formats):
        raise MethodError("TIMESTAMP_PARSE_FAILED", "Declared timestamp formats are invalid")
    text = value.strip() if isinstance(value, str) else ""
    for pattern in formats:
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    raise MethodError("TIMESTAMP_PARSE_FAILED", "Timestamp does not match a declared format")


def availability_rank_micro(local_start):
    """Global rank in whole microseconds since the epoch of a naive UTC start (exact integers)."""
    if not isinstance(local_start, datetime) or local_start.tzinfo is not None:
        raise MethodError("TIMESTAMP_PARSE_FAILED", "Rank requires a naive local datetime")
    seconds = int(local_start.replace(tzinfo=UTC, microsecond=0).timestamp())
    return seconds * 1_000_000 + local_start.microsecond


def capture_site_clock(evidence):
    """Wall clock that decides capture-day membership and plausible hours.

    The 2017 method parses local wall-clock text, so the parsed value already is the site's
    clock. The corrected CSE-CIC-IDS2018 exporter writes UTC while its files are named by the
    capture site's local day (Ottawa, EST in February-March 2018): a capture that runs past
    19:00 local crosses midnight UTC without leaving its day. `capture_site_offset` declares
    that fixed offset; it shifts the clock used for `capture_day` and the plausible range and
    never touches the rank, which stays UTC microseconds (feature 005, T450).
    """
    offset = evidence.get("capture_site_offset")
    if offset is None:
        return lambda local_start: local_start
    if evidence.get("unit") != "microseconds_since_epoch" or evidence.get("timezone") != "+00:00":
        raise MethodError(
            "INCOMPARABLE_CLOCKS", "capture_site_offset only applies to the UTC microsecond method"
        )
    delta = _offset(offset).utcoffset(None)

    def site_clock(utc_start):
        if not isinstance(utc_start, datetime) or utc_start.tzinfo is not None:
            raise MethodError("TIMESTAMP_PARSE_FAILED", "Site clock requires a naive UTC datetime")
        return utc_start + delta

    return site_clock


def units_per_second(unit):
    """Rank units in one second for a declared `unit` (an evidence dict or the unit string)."""
    if isinstance(unit, dict):
        unit = unit.get("unit")
    if unit not in UNITS_PER_SECOND:
        raise MethodError("UNSUPPORTED_UNIT", "Unknown availability rank unit")
    return UNITS_PER_SECOND[unit]


def _clock(text):
    match = _CLOCK_TIME.fullmatch(text) if isinstance(text, str) else None
    if match is None or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        raise MethodError("LOCAL_RANGE_IMPLAUSIBLE", "Plausible range must use HH:MM bounds")
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60


def in_plausible_range(local_start, plausible_local_range):
    """Inclusive check of the local time of day against declared HH:MM bounds."""
    if not isinstance(plausible_local_range, list) or len(plausible_local_range) != 2:
        raise MethodError("LOCAL_RANGE_IMPLAUSIBLE", "Plausible range needs two HH:MM bounds")
    start, end = (_clock(v) for v in plausible_local_range)
    if start >= end:
        raise MethodError("LOCAL_RANGE_IMPLAUSIBLE", "Plausible range must be increasing")
    seconds = local_start.hour * 3600 + local_start.minute * 60 + local_start.second
    return start <= seconds <= end


def capture_day(local_start):
    return local_start.date().isoformat()
