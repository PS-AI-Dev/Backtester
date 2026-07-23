"""Entry point: ``python -m webui`` serves the UI on http://127.0.0.1:8765."""

import uvicorn

from webui.app import create_app
from webui.settings import Settings


def main() -> None:
    uvicorn.run(create_app(Settings.from_env()), host="127.0.0.1", port=8765)


if __name__ == "__main__":
    main()
