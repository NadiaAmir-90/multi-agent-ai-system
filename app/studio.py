"""Launch the local Website Studio stack with python -m app.studio."""

from app.background_tasks.launcher import run

if __name__ == "__main__":
    run()
