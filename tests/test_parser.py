from app.services.parser import parse_logs, template_of


def test_parses_timestamp_and_level():
    (e,) = parse_logs("2026-12-28T10:00:00Z ERROR payments failed id=123456")
    assert e.level == "ERROR" and e.timestamp.startswith("2026-12-28")


def test_template_normalises_volatile_tokens():
    a = template_of("user 123456 from 10.0.0.1 timed out after 250ms")
    b = template_of("user 999999 from 192.168.1.9 timed out after 900ms")
    assert a == b


def test_blank_lines_skipped():
    assert len(parse_logs("\n\n2026-12-28 10:00:00 INFO ok\n")) == 1
