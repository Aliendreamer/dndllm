"""What everything that talks to MLflow shares: its settings, and how to reach the server."""

from __future__ import annotations

import os

from dndllm.config_util import ConfigError, text_field

# MLflow's own defaults retry for minutes; nothing here may wait that long for a dead server.
_GIVE_UP_SOON = {
    "MLFLOW_HTTP_REQUEST_MAX_RETRIES": "1",
    "MLFLOW_HTTP_REQUEST_TIMEOUT": "10",
    "MLFLOW_ASYNC_TRACE_LOGGING_RETRY_TIMEOUT": "10",
    "MLFLOW_DISABLE_AGENT_HINT": "1",  # an advert on the screen
}


def mlflow_settings(raw: dict, experiment_key: str) -> tuple[str | None, str | None]:
    """The server and the experiment to send to: both, or neither."""
    keys = ("mlflow_tracking_uri", experiment_key)
    given = sum(k in raw for k in keys)
    if not given:
        return None, None
    if given == 1:
        raise ConfigError(f"set both {keys[0]} and {keys[1]}, or neither")
    uri, experiment = (text_field(raw, k, "config") for k in keys)
    if not uri.startswith(("http://", "https://")):
        raise ConfigError(
            f"config.mlflow_tracking_uri must start with http:// or https://, got {uri!r}"
        )
    return uri, experiment


def use_server(uri: str) -> None:
    """Call before importing mlflow. The address replaces one from the environment: book text
    must not go to any other server."""
    os.environ["MLFLOW_TRACKING_URI"] = uri
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"  # read at import: no usage reports go out
    for name, value in _GIVE_UP_SOON.items():
        os.environ.setdefault(name, value)
