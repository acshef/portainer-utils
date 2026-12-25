import logging
import typing as t

from .client import PortainerClient
from .const import *
from .settings import Settings


logger = logging.getLogger(__name__)


def get_version_info() -> dict[str, str]:
    """Return structured version metadata."""
    return {"name": APP_NAME, "version": APP_VERSION}


def format_version_text() -> str:
    """Return plaintext version string."""
    return f"{APP_NAME} {APP_VERSION}"


def format_redeploy_summary(result: dict[str, t.Any], stack_name: str) -> str:
    """Build a concise human-readable summary for a redeployed stack."""
    name = result.get("Name") or stack_name
    stack_id = result.get("Id")
    endpoint_id = result.get("EndpointId") or result.get("EndpointID")
    details = []
    if stack_id is not None:
        details.append(f"id={stack_id}")
    if endpoint_id is not None:
        details.append(f"endpointId={endpoint_id}")
    suffix = f" ({', '.join(details)})" if details else ""
    return f"Redeployed stack '{name}'{suffix}."


def redeploy_stack(
    settings: Settings,
    name: str,
    *,
    endpoint: str | int | None = None,
    prune: bool | None = None,
    pull_image: bool | None = None,
    timeout: float | None = None,
    client_factory: t.Callable[..., PortainerClient] = PortainerClient,
) -> dict[str, t.Any]:
    """Redeploy an existing web-editor Portainer stack."""
    if not name or not name.strip():
        raise ValueError("Stack name is required.")
    if not settings.url:
        raise ValueError("Portainer URL is required (--url / PORTAINER_URL / [portainer].url).")
    if not settings.token:
        raise ValueError("Portainer token is required (--token / PORTAINER_TOKEN / [portainer].token).")

    resolved_prune = settings.stack_redeploy_prune if prune is None else prune
    resolved_pull = settings.stack_redeploy_pull_image if pull_image is None else pull_image
    resolved_timeout = settings.timeout if timeout is None else timeout

    logger.info(
        "Redeploying stack %r (endpoint=%r, prune=%s, pull_image=%s, timeout=%s)",
        name,
        endpoint,
        resolved_prune,
        resolved_pull,
        resolved_timeout,
    )
    with client_factory(
        settings.url,
        settings.token,
        verify_ssl=settings.verify_ssl,
        timeout=resolved_timeout,
    ) as client:
        return client.redeploy_stack(
            name,
            endpoint=endpoint,
            prune=resolved_prune,
            pull_image=resolved_pull,
        )
