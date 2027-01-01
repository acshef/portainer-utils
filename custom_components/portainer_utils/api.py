import typing as t

import requests

from .const import DEFAULT_TIMEOUT, DEFAULT_VERIFY_SSL


class PortainerClient:
    """Client for interacting with the Portainer REST API."""

    def __init__(
        self,
        portainer_url: str,
        token: str,
        *,
        verify_ssl: bool = DEFAULT_VERIFY_SSL,
        timeout: float = DEFAULT_TIMEOUT,
        session: requests.Session | None = None,
    ):
        self.portainer_url = portainer_url.rstrip("/")
        self.timeout = timeout
        self._owns_session = session is None
        self.session = session or requests.Session()
        self.session.verify = verify_ssl
        self.session.headers.update(self.auth_headers(token))

    def __enter__(self) -> t.Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying requests session if owned by this client."""
        if self._owns_session:
            self.session.close()

    def _url(self, path: str) -> str:
        return f"{self.portainer_url}{path}"

    def list_endpoints(self) -> list[dict[str, t.Any]]:
        """Return all environments/endpoints visible to the token."""
        resp = self.session.get(self._url("/api/endpoints"), timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def resolve_endpoint_id(self, endpoint: str | int) -> int:
        """Resolve an endpoint name or numeric ID string to its numeric ID."""
        if isinstance(endpoint, int):
            return endpoint
        if endpoint.isdigit():
            return int(endpoint)

        endpoints = self.list_endpoints()
        matches = [ep for ep in endpoints if ep.get("Name") == endpoint]
        if not matches:
            raise RuntimeError(f"Endpoint '{endpoint}' was not found in Portainer.")
        if len(matches) > 1:
            ids = ", ".join(str(ep.get("Id")) for ep in matches)
            raise RuntimeError(
                f"Multiple endpoints named '{endpoint}' found (ids: {ids}); pass a numeric endpoint ID to --endpoint."
            )
        return int(matches[0]["Id"])

    def list_stacks(self) -> list[dict[str, t.Any]]:
        """Return all stacks visible to the token."""
        resp = self.session.get(self._url("/api/stacks"), timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def get_stack(self, stack_name: str, *, endpoint: str | int | None = None) -> dict[str, t.Any]:
        """Find a single stack by name, optionally filtered by endpoint."""
        endpoint_id = self.resolve_endpoint_id(endpoint) if endpoint is not None else None
        stacks = self.list_stacks()
        matches = [s for s in stacks if s.get("Name") == stack_name]
        if endpoint_id is not None:
            matches = [s for s in matches if (s.get("EndpointId") or s.get("EndpointID")) == endpoint_id]

        if not matches:
            suffix = f" on endpoint {endpoint_id}" if endpoint_id is not None else ""
            raise RuntimeError(f"Stack '{stack_name}'{suffix} was not found in Portainer.")

        if len(matches) > 1:
            candidates = ", ".join(
                f"id={s.get('Id')} (endpointId={s.get('EndpointId') or s.get('EndpointID')})" for s in matches
            )
            raise RuntimeError(
                f"Multiple stacks named '{stack_name}' found ({candidates}); pass --endpoint to select one."
            )

        return matches[0]

    def get_stack_file(self, stack_id: int) -> str:
        """Fetch the Compose/stack file content for a stack."""
        resp = self.session.get(
            self._url(f"/api/stacks/{stack_id}/file"),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["StackFileContent"]

    def redeploy_stack(
        self,
        stack_name: str,
        *,
        endpoint: str | int | None = None,
        prune: bool = False,
        pull_image: bool = True,
    ) -> dict[str, t.Any]:
        """Fetch an existing web-editor stack's compose file and redeploy it."""
        stack = self.get_stack(stack_name, endpoint=endpoint)
        git_cfg = stack.get("GitConfig")
        if isinstance(git_cfg, dict) and git_cfg.get("URL"):
            raise RuntimeError(f"Stack '{stack_name}' is Git-backed; this script only redeploys web-editor stacks.")

        stack_id = stack["Id"]
        endpoint_id = stack.get("EndpointId") or stack.get("EndpointID")
        stack_file_content = self.get_stack_file(stack_id)

        params: dict[str, t.Any] = {}
        if endpoint_id is not None:
            params["endpointId"] = endpoint_id

        payload = {
            "stackFileContent": stack_file_content,
            "env": stack.get("Env") or [],
            "prune": prune,
            "pullImage": pull_image,
            "repullImageAndRedeploy": pull_image,
        }

        resp = self.session.put(
            self._url(f"/api/stacks/{stack_id}"),
            params=params,
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    @classmethod
    def auth_headers(cls, token: str) -> dict[str, str]:
        # Support both Portainer API keys (X-API-Key) and JWTs (Authorization: Bearer).
        if token.startswith("eyJ") and token.count(".") == 2:
            return {"Authorization": f"Bearer {token}"}
        return {"X-API-Key": token}
