import logging
from pathlib import Path


def get_logger(log_file: str = "logs/pipeline.log") -> logging.Logger:
    path = Path(log_file)
    if path.parent != Path(""):
        path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("bbc_pipeline")
    logger.setLevel(logging.INFO)

    if logger.handlers:
        return logger

    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    file_handler = logging.FileHandler(path, encoding="utf-8")
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

    return logger
