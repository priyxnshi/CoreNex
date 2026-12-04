"""Verify CoreNex's DagsHub Git, DVC and MLflow connections."""

import argparse
import base64
import os
from pathlib import Path
import subprocess

import requests
from dagshub.auth import get_token

ROOT = Path(__file__).resolve().parents[1]
HOST = "https://dagshub.com"
REPO = "priyxnshi/CoreNex"
DATA_TARGETS = ("data/raw/approved.dvc", "phase1_prepare")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-data", action="store_true", help="push approved DVC objects and run MLflow tracking")
    args = parser.parse_args()
    bin_dir = ROOT / ".venv-phase1" / "Scripts"
    python = bin_dir / "python.exe"
    dvc = bin_dir / "dvc.exe"
    if not python.is_file() or not dvc.is_file():
        parser.exit(1, "Run scripts/phase1.ps1 Setup first.\n")

    token = os.getenv("DAGSHUB_USER_TOKEN")
    if not token:
        try:
            token = get_token(host=HOST, fail_if_no_token=True)
        except RuntimeError:
            parser.exit(1, "DagsHub sign-in is required. Run the official DagsHub login command.\n")

    username = os.getenv("MLFLOW_TRACKING_USERNAME") or REPO.split("/")[0]
    try:
        response = requests.get(f"{HOST}/api/v1/repos/{REPO}", auth=(username, token), timeout=15)
        response.raise_for_status()
    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else "network unavailable"
        parser.exit(1, f"DagsHub could not verify access to {REPO} ({status}).\n")
    private = response.json().get("private")
    visibility = {True: "private", False: "public"}.get(private, "visibility not returned")
    print(f"DagsHub repository {REPO}: {visibility}", flush=True)

    env = dict(os.environ, AWS_ACCESS_KEY_ID=token, AWS_SECRET_ACCESS_KEY=token,
               AWS_EC2_METADATA_DISABLED="true", MLFLOW_TRACKING_USERNAME=username,
               MLFLOW_TRACKING_PASSWORD=token, MLFLOW_TRACKING_URI=f"{HOST}/{REPO}.mlflow",
               PYTHONIOENCODING="utf-8")
    # Scope the Git credential to DagsHub and keep it out of command arguments and config files.
    basic = base64.b64encode(f"{username}:{token}".encode()).decode()
    git_env = dict(env, GIT_TERMINAL_PROMPT="0", GIT_CONFIG_COUNT="1",
                   GIT_CONFIG_KEY_0=f"http.{HOST}/.extraHeader",
                   GIT_CONFIG_VALUE_0=f"Authorization: Basic {basic}")
    subprocess.run(["git", "-c", "credential.helper=", "ls-remote", "--heads", "dagshub"],
                   cwd=ROOT, env=git_env, check=True)
    mlflow_probe = ("from mlflow import MlflowClient; "
                    "MlflowClient().search_experiments(max_results=1); "
                    "print('DagsHub MLflow access verified.')")
    subprocess.run([python, "-c", mlflow_probe], cwd=ROOT, env=env, check=True)
    if args.publish_data:
        subprocess.run([dvc, "push", "-r", "dagshub", *DATA_TARGETS], cwd=ROOT, env=env, check=True)
        subprocess.run([python, "-m", "corenex.ingestion", "track"], cwd=ROOT, env=env, check=True)
    subprocess.run([dvc, "status", "-c", "-r", "dagshub", *DATA_TARGETS],
                   cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
