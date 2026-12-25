import unittest

import requests

from portainer_utils.app import create_app
from portainer_utils.const import *
from portainer_utils.settings import Settings


class _FakePortainerClient:
    def __init__(self, response: dict | Exception) -> None:
        self.init_args: tuple[tuple, dict] | None = None
        self.calls: list[tuple[tuple, dict]] = []
        self.closed = False
        self._response = response

    def factory(self, *args, **kwargs):
        self.init_args = (args, kwargs)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        self.closed = True

    def redeploy_stack(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


class AppTests(unittest.TestCase):
    def test_root_and_version_plaintext_and_json(self) -> None:
        app = create_app(settings=Settings(json_output=False))
        client = app.test_client()

        for path in ("/", "/version"):
            resp = client.get(path)
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.mimetype, "text/plain")
            self.assertEqual(resp.get_data(as_text=True), f"{APP_NAME} {APP_VERSION}")

            resp_json = client.get(f"{path}?json=true")
            self.assertEqual(resp_json.status_code, 200)
            self.assertEqual(
                resp_json.get_json(),
                {"name": APP_NAME, "version": APP_VERSION},
            )

    def test_help_plaintext_and_json(self) -> None:
        app = create_app(settings=Settings(json_output=False))
        client = app.test_client()

        resp = client.get("/help")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "text/plain")
        text = resp.get_data(as_text=True)
        for expected in ("GET /", "GET /version", "GET /help", "POST /stack-redeploy"):
            self.assertIn(expected, text)

        resp_json = client.get("/help?json=true")
        self.assertEqual(resp_json.status_code, 200)
        data = resp_json.get_json()
        self.assertEqual(data["name"], APP_NAME)
        paths = [ep["path"] for ep in data["endpoints"]]
        self.assertEqual(paths, ["/", "/version", "/help", "/stack-redeploy"])

    def test_stack_redeploy_query_params_and_output_modes(self) -> None:
        stack_resp = {"Id": 9, "Name": "web", "EndpointId": 2}
        fake = _FakePortainerClient(stack_resp)
        settings = Settings(
            url="https://portainer.example.com",
            token="ptr_server",
            timeout=30.0,
            verify_ssl=True,
            json_output=False,
        )
        app = create_app(settings=settings, client_factory=fake.factory)
        client = app.test_client()

        resp = client.post("/stack-redeploy?name=web&endpoint=prod&prune=true&pull-image=false&timeout=12&json=true")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp.get_json(),
            {"status": "ok", "command": "stack-redeploy", "result": stack_resp},
        )
        self.assertEqual(
            fake.init_args,
            (
                ("https://portainer.example.com", "ptr_server"),
                {"verify_ssl": True, "timeout": 12.0},
            ),
        )
        self.assertEqual(
            fake.calls[-1],
            (("web",), {"endpoint": "prod", "prune": True, "pull_image": False}),
        )

        resp_text = client.post("/stack-redeploy?name=web")
        self.assertEqual(resp_text.status_code, 200)
        self.assertEqual(resp_text.mimetype, "text/plain")
        self.assertEqual(
            resp_text.get_data(as_text=True),
            "Redeployed stack 'web' (id=9, endpointId=2).",
        )

    def test_validation_and_error_mapping(self) -> None:
        settings = Settings(url="https://p", token="tok", json_output=True)
        app = create_app(settings=settings)
        client = app.test_client()

        for qs in (
            "",
            "?name=web&unknown=1",
            "?name=web&prune=maybe",
            "?name=web&timeout=-5",
            "?name=a&name=b",
            "?name=web&pull-image=true&pull_image=false",
        ):
            resp = client.post(f"/stack-redeploy{qs}")
            self.assertEqual(resp.status_code, 400, msg=f"Failed for {qs!r}")
            self.assertIsInstance(resp.get_json(), dict)

        for exc, expected_status in (
            (RuntimeError("Stack 'web' was not found in Portainer."), 404),
            (RuntimeError("Multiple stacks named 'web' found (id=1, id=2)."), 409),
            (RuntimeError("Stack 'web' is Git-backed."), 400),
            (requests.Timeout("timed out"), 504),
            (requests.ConnectionError("connection refused"), 502),
        ):
            fake = _FakePortainerClient(exc)
            err_app = create_app(settings=settings, client_factory=fake.factory)
            resp = err_app.test_client().post("/stack-redeploy?name=web")
            self.assertEqual(resp.status_code, expected_status)
            self.assertIsInstance(resp.get_json(), dict)
