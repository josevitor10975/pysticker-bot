from app.celery_app import celery_app


@celery_app.task(name="app.tasks.diagnostics.echo")
def diagnostic_echo(value: str) -> dict[str, str]:
    """Return a payload to verify Celery worker and result-backend communication."""
    return {
        "status": "ok",
        "message": "PySticker Celery task executed successfully.",
        "received": value,
    }
