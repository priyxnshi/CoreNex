"""Generate Compose credentials into a new private directory."""

import secrets
from pathlib import Path


def main():
    output = Path(".deploy-secrets")
    output.mkdir(mode=0o700)
    owner = secrets.token_urlsafe(32)
    runtime = secrets.token_urlsafe(32)
    files = {
        "postgres-password": owner,
        "runtime-password": runtime,
        "owner-dsn": f"postgresql://corenex_owner:{owner}@database:5432/corenex",
        "runtime-dsn": f"postgresql://corenex_runtime:{runtime}@database:5432/corenex",
        "metrics-token": secrets.token_urlsafe(32),
    }
    for name, value in files.items():
        path = output / name
        path.write_text(value + "\n", encoding="ascii")
        path.chmod(0o444)
    print("Compose secret files created in .deploy-secrets")


if __name__ == "__main__":
    main()
