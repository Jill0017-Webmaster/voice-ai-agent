"""Unit tests for deterministic Python rules (no DB or LLM required)."""

from app.rules import check_opt_out, check_safety, check_unavailability, parse_menu_input


def test_safety_english_and_hindi():
    assert check_safety("There is a burning smell") is True
    assert check_safety("AC me se dhuan nikal raha hai") is True
    assert check_safety("jalne ki badboo aa rahi hai") is True
    assert check_safety("तार से चिंगारी और करंट आ रहा है") is True
    assert check_safety("Cooling is low") is False


def test_opt_out_phrases():
    assert check_opt_out("Do not call me again") is True
    assert check_opt_out("Please don't call again") is True
    assert check_opt_out("Dobara call mat karo") is True
    assert check_opt_out("Confirm my visit") is False


def test_parse_menu_input():
    assert parse_menu_input("1") == "1"
    assert parse_menu_input("press 2") == "2"
    assert parse_menu_input("3") == "3"
    assert parse_menu_input("7") == "wrong_key"
    assert parse_menu_input("") == "no_answer"
    assert parse_menu_input("no_answer") == "no_answer"
    assert parse_menu_input("Actually I will not be home") == "free_text"


def test_unavailability():
    assert check_unavailability("Actually, I will not be home") is True
    assert check_unavailability("Main ghar par nahi rahunga") is True
    assert check_unavailability("14-16 works") is False
