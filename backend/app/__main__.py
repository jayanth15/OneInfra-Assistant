"""Run the API with `python -m app`."""

import uvicorn


def main() -> None:
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        # The SQLite database lives under data/. Writing to it must not trigger
        # a dev-server reload (that would kill in-flight webhook/agent tasks
        # and reset the in-memory WhatsApp session store).
        reload_excludes=["data", "data/*", "*.db", "*.db-*", ".venv", ".venv/*"],
    )


if __name__ == "__main__":
    main()
