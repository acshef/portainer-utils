from enum import StrEnum
from importlib.metadata import PackageNotFoundError, version
from logging import WARNING


APP_NAME = "portainer-utils"

try:
    APP_VERSION = version(APP_NAME)
except PackageNotFoundError:
    APP_VERSION = "local"

DEFAULT_CONFIG_FILE = ".portainerutilsrc"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 80

DEFAULT_TIMEOUT = 30.0
DEFAULT_VERIFY_SSL = True
DEFAULT_JSON = False
DEFAULT_STACK_REDEPLOY_PRUNE = False
DEFAULT_STACK_REDEPLOY_PULL_IMAGE = True
DEFAULT_LOG_LEVEL = WARNING
DEFAULT_LOG_FORMAT = "%(asctime)s - %(levelname)-8s - %(name)s - %(message)s"


class Command(StrEnum):
    APP = "app"
    HELP = "help"
    STACK_REDEPLOY = "stack-redeploy"
    VERSION = "version"


class EnvVar(StrEnum):
    HOST = "HOST"
    JSON = "PORTAINER_JSON"
    LOG_FORMAT = "PORTAINER_LOG_FORMAT"
    LOG_LEVEL = "PORTAINER_LOG_LEVEL"
    PORT = "PORT"
    STACK_REDEPLOY_PRUNE = "PORTAINER_STACK_REDEPLOY_PRUNE"
    STACK_REDEPLOY_PULL_IMAGE = "PORTAINER_STACK_REDEPLOY_PULL_IMAGE"
    TIMEOUT = "PORTAINER_TIMEOUT"
    TOKEN = "PORTAINER_TOKEN"
    URL = "PORTAINER_URL"
    VERIFY_SSL = "PORTAINER_VERIFY_SSL"
