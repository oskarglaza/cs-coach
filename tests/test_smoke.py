import cs_coach


def test_main_runs(capsys) -> None:
    cs_coach.main()
    assert "pre-alpha" in capsys.readouterr().out
