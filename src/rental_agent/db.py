import os

import psycopg

from rental_agent.config import load_env


def connect(**kwargs) -> psycopg.Connection:
    load_env()
    return psycopg.connect(os.environ["DATABASE_URL"], **kwargs)
