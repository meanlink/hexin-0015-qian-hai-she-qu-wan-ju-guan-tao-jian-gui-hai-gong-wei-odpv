from .demo_calendar import seed_calendar
from .demo_circulation import seed_kits


def seed(conn):
    seed_kits(conn)
    seed_calendar(conn)
