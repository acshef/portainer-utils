import unittest

from custom_components.portainer_utils.api import PortainerClient


class _Response:
    def __init__(self, payload: dict | list) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict | list:
        return self._payload


class _Session:
    def __init__(self, responses: list[_Response]) -> None:
        self.headers: dict[str, str] = {}
        self.verify = True
        self._responses = iter(responses)
        self.calls: list[tuple[str, str, dict]] = []

    def get(self, url: str, **kwargs: dict) -> _Response:
        self.calls.append(("GET", url, kwargs))
        return next(self._responses)

    def put(self, url: str, **kwargs: dict) -> _Response:
        self.calls.append(("PUT", url, kwargs))
        return next(self._responses)


class PortainerClientTests(unittest.TestCase):
    def test_auth_headers_support_api_keys_and_jwts(self) -> None:
        self.assertEqual(
            PortainerClient.auth_headers("ptr_example"),
            {"X-API-Key": "ptr_example"},
        )
        self.assertEqual(
            PortainerClient.auth_headers("eyJheader.payload.signature"),
            {"Authorization": "Bearer eyJheader.payload.signature"},
        )

    def test_redeploy_stack_fetches_file_and_sends_options(self) -> None:
        session = _Session(
            [
                _Response(
                    [
                        {
                            "Id": 8,
                            "Name": "web",
                            "EndpointId": 3,
                            "Env": [{"name": "MODE", "value": "prod"}],
                        }
                    ]
                ),
                _Response({"StackFileContent": "services: {}"}),
                _Response({"Id": 8, "Name": "web"}),
            ]
        )
        client = PortainerClient(
            "https://portainer.example.com/",
            "ptr_example",
            verify_ssl=False,
            timeout=12,
            session=session,
        )

        result = client.redeploy_stack(
            "web",
            endpoint=3,
            prune=True,
            pull_image=False,
        )

        self.assertEqual(result, {"Id": 8, "Name": "web"})
        self.assertFalse(session.verify)
        self.assertEqual(session.headers, {"X-API-Key": "ptr_example"})
        self.assertEqual(
            session.calls,
            [
                (
                    "GET",
                    "https://portainer.example.com/api/stacks",
                    {"timeout": 12},
                ),
                (
                    "GET",
                    "https://portainer.example.com/api/stacks/8/file",
                    {"timeout": 12},
                ),
                (
                    "PUT",
                    "https://portainer.example.com/api/stacks/8",
                    {
                        "params": {"endpointId": 3},
                        "json": {
                            "stackFileContent": "services: {}",
                            "env": [{"name": "MODE", "value": "prod"}],
                            "prune": True,
                            "pullImage": False,
                            "repullImageAndRedeploy": False,
                        },
                        "timeout": 12,
                    },
                ),
            ],
        )


if __name__ == "__main__":
    unittest.main()
