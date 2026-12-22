import json
import os
import time

import click
import llm
from llm.default_plugins.openai_models import AsyncChat, Chat

CACHE_SECONDS = 3600
# The public model list has no type field. Image and video models are not for chat.
NOT_CHAT = ("seedream", "seedance")


def base_url():
    return os.environ.get("NODEHELIX_BASE_URL", "https://nodehelix.io/api/v1")


def cache_path():
    return llm.user_dir() / "nodehelix_models.json"


def download_model_ids():
    """Fetch the public model list (no key needed) and save it."""
    import httpx  # deferred: keeps `llm --help` fast

    response = httpx.get(f"{base_url()}/models", timeout=10, follow_redirects=True)
    response.raise_for_status()
    ids = [
        model["id"]
        for model in response.json()["data"]
        if not model["id"].startswith(NOT_CHAT)
    ]
    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.{os.getpid()}")
    partial.write_text(json.dumps(ids))
    partial.replace(path)
    return ids


def cached_model_ids():
    """The saved model IDs, or None if there is no usable cache."""
    try:
        return json.loads(cache_path().read_text())
    except (OSError, ValueError):
        return None


def get_model_ids():
    cached = cached_model_ids()
    if cached is not None:
        if time.time() - cache_path().stat().st_mtime < CACHE_SECONDS:
            return cached
    try:
        return download_model_ids()
    except Exception as error:
        # This runs for every llm command, so it must never stop one.
        if cached is None:
            click.echo(f"Could not load the NodeHelix models: {error}", err=True)
            return []
        cache_path().touch()  # keep the old list and try again in an hour
        return cached


class _NodeHelix:
    needs_key = "nodehelix"
    key_env_var = "NODEHELIX_API_KEY"

    def __init__(self, model_id):
        super().__init__(
            model_id=f"nodehelix/{model_id}",
            model_name=model_id,
            api_base=base_url(),
            vision=True,
            reasoning=True,
            supports_tools=True,
        )
        self.attachment_types.discard("application/pdf")

    def __str__(self):
        return f"NodeHelix: {self.model_id}"


def explain(error):
    """NodeHelix explains errors in `detail`, which the openai library leaves out."""
    try:
        detail = error.response.json()["detail"]
    except (KeyError, TypeError, ValueError):
        return str(error)
    if isinstance(detail, list):
        detail = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in detail
        )
    return f"{detail} (HTTP {error.status_code})"


class NodeHelixChat(_NodeHelix, Chat):
    def execute(self, *args, **kwargs):
        import openai

        try:
            yield from super().execute(*args, **kwargs)
        except openai.APIStatusError as error:
            raise llm.ModelError(explain(error)) from error


class NodeHelixAsyncChat(_NodeHelix, AsyncChat):
    async def execute(self, *args, **kwargs):
        import openai

        try:
            async for event in super().execute(*args, **kwargs):
                yield event
        except openai.APIStatusError as error:
            raise llm.ModelError(explain(error)) from error


@llm.hookimpl
def register_models(register):
    # Like other remote-API plugins: no requests until a key is set.
    if not llm.get_key("", "nodehelix", "NODEHELIX_API_KEY"):
        return
    for model_id in get_model_ids():
        register(NodeHelixChat(model_id), NodeHelixAsyncChat(model_id))


@llm.hookimpl
def register_commands(cli):
    @cli.group()
    def nodehelix():
        "Commands for the llm-nodehelix plugin"

    @nodehelix.command()
    def refresh():
        "Update the saved list of NodeHelix models"
        before = set(cached_model_ids() or [])
        try:
            after = set(download_model_ids())
        except Exception as error:
            raise click.ClickException(f"Could not load the NodeHelix models: {error}")
        for model_id in sorted(after - before):
            click.echo(f"Added nodehelix/{model_id}")
        for model_id in sorted(before - after):
            click.echo(f"Removed nodehelix/{model_id}")
        if after == before:
            click.echo("No changes")
