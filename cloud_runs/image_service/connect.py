import os

import sqlalchemy


def connect() -> sqlalchemy.engine.base.Engine:
    db_user = os.environ.get("DB_USER", "postgres")  # e.g. 'my-database-user'
    db_pass = os.environ["DB_PASS"]  # e.g. 'my-database-password'
    db_name = os.environ.get("DB_NAME", "images")  # e.g. 'my-database'
    db_host = os.environ.get("INSTANCE_HOST", "10.0.2.4")
    db_port = 5432

    pool = sqlalchemy.create_engine(
        sqlalchemy.engine.url.URL.create(
            drivername="postgresql+pg8000",
            username=db_user,
            password=db_pass,
            database=db_name,
            host=db_host,
            port=db_port,
        ),
        pool_size=5,
        max_overflow=2,
        pool_timeout=30,  # 30 seconds
        pool_recycle=1800,  # 30 minutes
    )
    return pool

def connect_replica() -> sqlalchemy.engine.base.Engine:
    db_user = os.environ.get("DB_USER", "postgres")  # e.g. 'my-database-user'
    db_pass = os.environ["DB_PASS"]  # e.g. 'my-database-password'
    db_name = os.environ.get("DB_NAME", "images")  # e.g. 'my-database'
    db_host = os.environ.get("REPLICA_HOST", "10.0.2.6")
    db_port = 5432

    pool = sqlalchemy.create_engine(
        sqlalchemy.engine.url.URL.create(
            drivername="postgresql+pg8000",
            username=db_user,
            password=db_pass,
            database=db_name,
            host=db_host,
            port=db_port,
        ),
        pool_size=5,
        max_overflow=2,
        pool_timeout=30,  # 30 seconds
        pool_recycle=1800,  # 30 minutes
    )
    return pool