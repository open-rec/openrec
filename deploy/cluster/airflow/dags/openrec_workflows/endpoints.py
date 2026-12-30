"""Application endpoints shared by bootstrap, publication and rollback tasks."""
import os

GATEWAY = os.getenv("OPENREC_APP_GATEWAY")
SERVER_HOST = GATEWAY or "rec-server"
REC_SERVER = f"http://{SERVER_HOST}:13579"
REC_CONSOLE = f"http://{GATEWAY or 'rec-console'}:8095"
RANK_ENGINE = f"http://{GATEWAY or 'rank-engine'}:8123"
