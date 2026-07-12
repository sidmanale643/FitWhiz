"""Lifecycle management for a locally self-hosted Supermemory server."""

import asyncio
import logging
import os
import shutil
from pathlib import Path
from urllib.parse import urlparse

from fitwhiz.config import Settings

logger = logging.getLogger(__name__)

_SILENCED_OUTPUT = "[better-auth/magic-link] `allowedAttempts` is ignored:"


class LocalSupermemoryServer:
    """Start a local server when needed and terminate only the child we started."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.process: asyncio.subprocess.Process | None = None
        self._output_tasks: list[asyncio.Task[None]] = []

    async def start(self) -> None:
        host, port = self._local_address()
        if host is None or not self.settings.supermemory_auto_start or await self._reachable(host, port):
            return

        executable = self._executable()
        if executable is None:
            raise RuntimeError(
                "Local Supermemory is enabled but supermemory-server is not installed. "
                "Install it with `npx supermemory local` or set FITWHIZ_SUPERMEMORY_SERVER_PATH."
            )

        env = os.environ.copy()
        env["PORT"] = str(port)
        env["SUPERMEMORY_EMBEDDING_PROVIDER"] = self.settings.supermemory_embedding_provider
        env["SUPERMEMORY_EMBEDDING_MODEL"] = self.settings.supermemory_embedding_model
        env["SUPERMEMORY_EMBEDDING_DIMENSIONS"] = str(self.settings.supermemory_embedding_dimensions)
        # Supermemory supports OpenAI-compatible providers. Reuse FitWhiz's
        # existing OpenRouter credentials unless the user supplied another one.
        if "OPENAI_API_KEY" not in env and self.settings.openrouter_api_key is not None:
            env["OPENAI_API_KEY"] = self.settings.openrouter_api_key.get_secret_value()
            env.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
            env.setdefault("OPENAI_MODEL", self.settings.openrouter_model)

        self.process = await asyncio.create_subprocess_exec(
            str(executable),
            cwd=Path.cwd(),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self._output_tasks = [
            asyncio.create_task(self._relay_output(self.process.stdout, "stdout")),
            asyncio.create_task(self._relay_output(self.process.stderr, "stderr")),
        ]
        for _ in range(80):
            if await self._reachable(host, port):
                return
            if self.process.returncode is not None:
                await self._finish_output()
                raise RuntimeError(
                    "supermemory-server exited during startup. Check .supermemory/error.log for details."
                )
            await asyncio.sleep(0.25)

        await self.stop()
        raise RuntimeError("supermemory-server did not become available within 20 seconds.")

    async def stop(self) -> None:
        if self.process is not None and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=5)
            except TimeoutError:
                self.process.kill()
                await self.process.wait()
        await self._finish_output()

    def _local_address(self) -> tuple[str | None, int]:
        parsed = urlparse(self.settings.supermemory_base_url)
        if parsed.hostname not in {"127.0.0.1", "localhost"}:
            return None, 0
        return parsed.hostname, parsed.port or 6767

    def _executable(self) -> Path | None:
        candidates = [
            Path(self.settings.supermemory_server_path).expanduser()
            if self.settings.supermemory_server_path
            else None,
            Path(shutil.which("supermemory-server")) if shutil.which("supermemory-server") else None,
            Path.home() / ".supermemory" / "bin" / "supermemory-server",
        ]
        return next((candidate for candidate in candidates if candidate and candidate.is_file() and os.access(candidate, os.X_OK)), None)

    @staticmethod
    async def _reachable(host: str, port: int) -> bool:
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=0.2)
        except OSError:
            return False
        writer.close()
        await writer.wait_closed()
        return True

    async def _relay_output(self, stream: asyncio.StreamReader | None, source: str) -> None:
        if stream is None:
            return
        while line := await stream.readline():
            message = line.decode(errors="replace").rstrip()
            if _SILENCED_OUTPUT in message:
                continue
            logger.info("supermemory_server_%s message=%s", source, message)

    async def _finish_output(self) -> None:
        if not self._output_tasks:
            return
        tasks, self._output_tasks = self._output_tasks, []
        await asyncio.gather(*tasks, return_exceptions=True)
