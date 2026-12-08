"""Exercise committed proxy routing against real API/indexes and an optional web image."""

import json
import os
import socket
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import httpx

from scripts.container_smoke import SLOW_APP, docker

PROXY = "nginxinc/nginx-unprivileged:stable-alpine@sha256:4714e0b1b2577eaa1a6131d07c958b67f0eb68e6d0521e90c6e5287db8cf0bc5"


def port() -> int:
    """Return a free loopback TCP port."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def write_configs(root: Path, api_port: int, web_port: int, edge_port: int) -> None:
    """Copy the proxy fixtures into `root` with the chosen loopback ports and the slow app."""
    for source in Path("tests/fixtures/proxy").glob("*.conf"):
        text = (
            source.read_text()
            .replace("api:8000", f"127.0.0.1:{api_port}")
            .replace("web:3000", f"127.0.0.1:{web_port}")
        )
        if source.name == "local-server.conf":
            text = text.replace("listen 8080;", f"listen 127.0.0.1:{edge_port};")
        (root / source.name).write_text(text)
    (root / "smoke_app.py").write_text(SLOW_APP.replace("sleep(2)", "sleep(0.15)"))


def api_command(name: str, root: Path, image: str, api_port: int, edge_port: int) -> list[str]:
    """`docker run` arguments for the API container serving the slow fixture app."""
    return [
        "run",
        "-d",
        "--name",
        name,
        "--network",
        "host",
        "--read-only",
        "--tmpfs",
        "/tmp",
        "-v",
        f"{root}:/smoke:ro",
        "-e",
        "PYTHONPATH=/app:/smoke",
        "-e",
        "AI_PROVIDER=fixture",
        "-e",
        "ALLOW_PAID_AI=false",
        "-e",
        f"DATABASE_URL={os.getenv('DATABASE_URL', 'postgresql://assistant:assistant@127.0.0.1:5433/assistant')}",
        "-e",
        f"NEO4J_URI={os.getenv('NEO4J_URI', 'bolt://127.0.0.1:7688')}",
        "-e",
        f"ALLOWED_ORIGINS=http://localhost:{edge_port},https://gonzalomartinperez.com",
        image,
        "uvicorn",
        "smoke_app:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(api_port),
        "--no-access-log",
        "--no-proxy-headers",
    ]


def web_command(name: str, web_image: str | None, api_image: str, web_port: int) -> list[str]:
    """`docker run` arguments for the committed web image, or a static fixture server."""
    if web_image:
        return [
            "run",
            "-d",
            "--name",
            name,
            "--network",
            "host",
            "--read-only",
            "--tmpfs",
            "/tmp",
            "--tmpfs",
            "/app/.next/cache:uid=1000,gid=1000,mode=0700,size=32m",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "-e",
            f"PORT={web_port}",
            "-e",
            "HOSTNAME=127.0.0.1",
            web_image,
        ]
    return [
        "run",
        "-d",
        "--name",
        name,
        "--network",
        "host",
        api_image,
        "python",
        "-m",
        "http.server",
        str(web_port),
        "--bind",
        "127.0.0.1",
        "--directory",
        "/tmp",
    ]


def proxy_command(name: str, root: Path) -> list[str]:
    """`docker run` arguments for the nginx edge with the rewritten configuration mounted."""
    mounts: list[str] = []
    for conf, destination in [
        ("nginx.conf", "nginx.conf"),
        ("local-server.conf", "assistant-server.conf"),
        ("routes.conf", "routes.conf"),
        ("api-proxy.conf", "api-proxy.conf"),
    ]:
        mounts += ["-v", f"{root / conf}:/etc/nginx/{destination}:ro"]
    return [
        "run",
        "-d",
        "--name",
        name,
        "--network",
        "host",
        "--read-only",
        "--tmpfs",
        "/tmp",
        *mounts,
        PROXY,
        "nginx",
        "-g",
        "daemon off;",
    ]


def wait_until_ready(client: httpx.Client, names: list[str]) -> None:
    """Poll /health/ready through the proxy for up to 40 seconds; include logs on timeout."""
    deadline = time.monotonic() + 40
    while True:
        try:
            if client.get("/health/ready").status_code == 200:
                return
        except httpx.TransportError:
            pass
        if time.monotonic() > deadline:
            raise RuntimeError(
                "proxy/API readiness timeout: " + "\n".join(docker("logs", name) for name in names)
            )
        time.sleep(0.2)


def check_routes(client: httpx.Client) -> None:
    """Pages and the OpenAPI schema are served with the /api prefix preserved exactly once."""
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    assert "/api/v1/session" in schema["paths"]
    assert not any("/api/api/" in path for path in schema["paths"])
    assert client.get("/api/api/v1/session").status_code == 404


def open_conversation(client: httpx.Client, origin: str) -> tuple[dict[str, str], str]:
    """Bootstrap a session and a conversation; a request without the CSRF token is refused."""
    response = client.post(
        "/api/v1/session",
        headers={"Origin": origin, "X-Session-Bootstrap": "1"},
        json={},
    )
    response.raise_for_status()
    assert "no-store" in response.headers["cache-control"]
    auth = {"Origin": origin, "X-CSRF-Token": response.json()["csrf_token"]}
    cid = client.post("/api/v1/conversations", headers=auth, json={}).json()["id"]
    assert (
        client.post("/api/v1/conversations", headers={"Origin": origin}, json={}).status_code == 403
    )
    return auth, cid


def check_cors(client: httpx.Client) -> None:
    """The portfolio origin is allowed on preflight and an unknown origin is not."""
    preflight = client.options(
        "/api/v1/conversations",
        headers={
            "Origin": "https://gonzalomartinperez.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-csrf-token,content-type",
        },
    )
    assert preflight.headers["access-control-allow-origin"] == "https://gonzalomartinperez.com"
    denied = client.options(
        "/api/v1/conversations",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in denied.headers


def stream_deltas(client: httpx.Client, cid: str, auth: dict[str, str]) -> tuple[str, list[float]]:
    """Stream until the second delta; return the run id and the delta arrival times."""
    timings: list[float] = []
    started = time.monotonic()
    with client.stream(
        "POST",
        f"/api/v1/conversations/{cid}/messages/stream",
        headers={**auth, "Idempotency-Key": str(uuid4())},
        json={"content": "What is Filomena?"},
    ) as stream:
        stream.raise_for_status()
        run_id = stream.headers["x-run-id"]
        for line in stream.iter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                if event["type"] == "message.delta":
                    timings.append(time.monotonic() - started)
                    if len(timings) == 2:
                        break
    return run_id, timings


def disconnect_state(client: httpx.Client, run_id: str) -> str:
    """Poll the run for up to 5 seconds until the dropped stream is recorded as interrupted."""
    deadline = time.monotonic() + 5
    state = ""
    while time.monotonic() < deadline:
        state = client.get(f"/api/v1/runs/{run_id}").json()["state"]
        if state == "interrupted":
            break
        time.sleep(0.1)
    return state


def main() -> None:
    """Run the proxy smoke test against the API and web images."""
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--image", default="portfolio-assistant-api:ci")
    args = parser.parse_args()
    web_image = os.environ.get("FRONTEND_IMAGE")
    api_port, web_port, edge_port = port(), port(), port()
    names = ["assistant-proxy-test-" + uuid4().hex[:10] for _ in range(3)]
    with tempfile.TemporaryDirectory(prefix="assistant-proxy-") as directory:
        root = Path(directory)
        root.chmod(0o755)
        write_configs(root, api_port, web_port, edge_port)
        try:
            docker(*api_command(names[0], root, args.image, api_port, edge_port))
            docker(*web_command(names[1], web_image, args.image, web_port))
            docker(*proxy_command(names[2], root))
            with httpx.Client(base_url=f"http://localhost:{edge_port}", timeout=20) as client:
                wait_until_ready(client, names)
                check_routes(client)
                origin = f"http://localhost:{edge_port}"
                auth, cid = open_conversation(client, origin)
                check_cors(client)
                run_id, timings = stream_deltas(client, cid, auth)
                assert timings[1] - timings[0] >= 0.08, "proxy buffered provider deltas"
                state = disconnect_state(client, run_id)
                assert state == "interrupted", state
                client.delete("/api/v1/session", headers=auth).raise_for_status()
                print(
                    json.dumps(
                        {
                            "passed": True,
                            "frontend": "committed image"
                            if web_image
                            else "routing fixture (not frontend acceptance)",
                            "paths_preserved": True,
                            "portfolio_cors": True,
                            "delta_gap_ms": round((timings[1] - timings[0]) * 1000, 1),
                            "disconnect_state": state,
                        },
                        indent=2,
                    )
                )
        finally:
            for name in reversed(names):
                docker("rm", "-f", name)


if __name__ == "__main__":
    main()
