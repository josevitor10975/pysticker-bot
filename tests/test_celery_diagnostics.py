from app.tasks.diagnostics import diagnostic_echo


def test_diagnostic_task_returns_received_value():
    result = diagnostic_echo.apply(args=["redis-cloud-check"]).get()

    assert result == {
        "status": "ok",
        "message": "PySticker Celery task executed successfully.",
        "received": "redis-cloud-check",
    }


def test_diagnostic_task_has_expected_name():
    assert diagnostic_echo.name == "app.tasks.diagnostics.echo"
