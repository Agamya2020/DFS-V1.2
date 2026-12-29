"""BFS local web launcher, separate from desktop data and other checkouts."""
import os
from pathlib import Path

from desktop_app import free_port, get_or_create_secret_key, run_server


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    data = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "BFS"
    data.mkdir(exist_ok=True, parents=True)
    os.environ.setdefault("DFS_DB_PATH", str(root / "db.sqlite3"))
    os.environ.setdefault("DFS_EVIDENCE_ROOT", str(root / "evidence_store"))
    os.environ.setdefault("DFS_SECRET_KEY", get_or_create_secret_key(data))
    os.environ.setdefault("DFS_STATIC_ROOT", str(data / "staticfiles"))
    os.environ.setdefault("DFS_ENABLE_LOCAL_SCAN", "1")
    os.environ["DFS_DEBUG"] = "0"
    os.environ["DFS_ALLOWED_HOSTS"] = "localhost,127.0.0.1"
    os.environ["DJANGO_SETTINGS_MODULE"] = "dfs_web.settings"

    import django
    django.setup()
    from django.core.management import call_command
    from billing.models import Plan
    call_command("migrate", interactive=False, verbosity=0)
    if not Plan.objects.exists():
        call_command("seed_plans", verbosity=0)
    call_command("collectstatic", interactive=False, verbosity=0)
    port = free_port(8010)
    print(f"BFS running at http://127.0.0.1:{port}/cases", flush=True)
    run_server(port)
