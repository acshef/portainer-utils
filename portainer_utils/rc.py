import configparser
import os
import pathlib


def load_rc_file(
    path: str | os.PathLike[str],
    parser: configparser.ConfigParser | None = None,
    encoding: str = "utf-8",
    *,
    required: bool = True,
) -> configparser.ConfigParser | None:
    """Load configuration from a ``.portainerutilsrc`` INI file.

    Interpolation is disabled so percent-style log format strings such as
    ``%(asctime)s`` are preserved verbatim.
    """
    rc_path = pathlib.Path(path)
    if not rc_path.is_file():
        if required:
            raise FileNotFoundError(f"Config file not found: {rc_path}")
        return None

    if parser is None:
        parser = configparser.ConfigParser(interpolation=None)

    parser.read(rc_path, encoding=encoding)
    return parser
