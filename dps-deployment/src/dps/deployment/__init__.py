"""Data Platform Studio deployment engine.

Takes a validated project to running containers with Docker Compose, through a ``ComposeRunner``
port so nothing here needs Docker to be tested (ADR-0021). Only the CLI uses this package; the HTTP
API does not deploy.
"""

from dps.deployment.deployer import (
    COMPOSE_FILE,
    ENV_EXAMPLE_FILE,
    ComposeOutcome,
    Deployer,
    DeployOutcome,
    DeployStatus,
    default_directory,
)
from dps.deployment.runner import ComposeResult, ComposeRunner, DockerComposeRunner
from dps.deployment.secrets import RequiredSecret, required_secrets

__version__ = "0.2.0"

__all__ = [
    "COMPOSE_FILE",
    "ENV_EXAMPLE_FILE",
    "ComposeOutcome",
    "ComposeResult",
    "ComposeRunner",
    "DeployOutcome",
    "DeployStatus",
    "Deployer",
    "DockerComposeRunner",
    "RequiredSecret",
    "__version__",
    "default_directory",
    "required_secrets",
]
