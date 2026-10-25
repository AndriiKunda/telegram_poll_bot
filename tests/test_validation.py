from datetime import time

import pytest

from services.validation import ValidationError, parse_time, validate_options, validate_question


class TestQuestion:
    def test_strips(self) -> None:
        assert validate_question("  Коли зустрічаємось?  ") == "Коли зустрічаємось?"

    @pytest.mark.parametrize("text", ["", "   ", "\n\t", None])
    def test_empty(self, text: str | None) -> None:
        with pytest.raises(ValidationError):
            validate_question(text)

    def test_max_length(self) -> None:
        assert len(validate_question("a" * 300)) == 300
        with pytest.raises(ValidationError):
            validate_question("a" * 301)

    def test_length_counted_after_strip(self) -> None:
        assert len(validate_question("  " + "a" * 300 + "  ")) == 300


class TestOptions:
    def test_ok_and_empty_lines_ignored(self) -> None:
        assert validate_options("Так\n\n  Ні  \n\n", 12) == ["Так", "Ні"]

    def test_windows_line_endings(self) -> None:
        assert validate_options("Так\r\nНі", 12) == ["Так", "Ні"]

    @pytest.mark.parametrize("text", ["", "Тільки один", "Один\n\n   \n"])
    def test_too_few(self, text: str) -> None:
        with pytest.raises(ValidationError):
            validate_options(text, 12)

    def test_too_many(self) -> None:
        assert len(validate_options("\n".join(str(i) for i in range(12)), 12)) == 12
        with pytest.raises(ValidationError):
            validate_options("\n".join(str(i) for i in range(13)), 12)

    def test_max_from_config(self) -> None:
        with pytest.raises(ValidationError):
            validate_options("1\n2\n3", 2)

    def test_option_length(self) -> None:
        assert validate_options("a" * 100 + "\nb", 12)[0] == "a" * 100
        with pytest.raises(ValidationError, match="№1"):
            validate_options("a" * 101 + "\nb", 12)

    def test_duplicates_case_insensitive(self) -> None:
        with pytest.raises(ValidationError):
            validate_options("Так\nНі\nтАК", 12)

    def test_duplicates_after_strip(self) -> None:
        with pytest.raises(ValidationError):
            validate_options("Так\n  Так  ", 12)


class TestTime:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("18:30", time(18, 30)),
            ("08:05", time(8, 5)),
            ("8:05", time(8, 5)),
            ("0:00", time(0, 0)),
            ("00:00", time(0, 0)),
            ("23:59", time(23, 59)),
            (" 9:15 ", time(9, 15)),
        ],
    )
    def test_valid(self, text: str, expected: time) -> None:
        assert parse_time(text) == expected

    @pytest.mark.parametrize(
        "text",
        ["24:00", "12:60", "7:5", "123:00", "12-30", "1230", "12:30:00", "", "abc", "-1:30", None],
    )
    def test_invalid(self, text: str | None) -> None:
        with pytest.raises(ValidationError):
            parse_time(text)
