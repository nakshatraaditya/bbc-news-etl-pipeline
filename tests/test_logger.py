import logging

import pytest

from bbc_pipeline.logger import get_logger


@pytest.fixture(autouse=True)
def reset_logger():
    """get_logger memoises handlers on a module-level logger."""
    logger = logging.getLogger("bbc_pipeline")
    saved = logger.handlers[:]
    logger.handlers.clear()
    yield
    logger.handlers[:] = saved


class TestGetLogger:
    def test_creates_missing_log_directory(self, tmp_path):
        log_file = tmp_path / "nested" / "deeper" / "pipeline.log"
        get_logger(str(log_file)).info("hello")
        assert log_file.exists()

    def test_accepts_bare_filename_without_directory(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        get_logger("pipeline.log").info("hello")
        assert (tmp_path / "pipeline.log").exists()

    def test_does_not_stack_duplicate_handlers(self, tmp_path):
        first = get_logger(str(tmp_path / "a.log"))
        before = len(first.handlers)
        again = get_logger(str(tmp_path / "a.log"))
        assert again is first
        assert len(again.handlers) == before
