import os
import sqlalchemy as sqla


database_desc = 'mysql+mysqlconnector://' + os.environ.get("MYSQL_PYSHOWWWCASE_PROTICELLI_USER", "") + ':' + os.environ.get("MYSQL_PYSHOWWWCASE_PROTICELLI_PASSWORD", "") + '@' + os.environ.get("MYSQL_HOSTNAME", "") + ':' + os.environ.get("MYSQL_PORT", "0") + '/' + os.environ.get("MYSQL_PYSHOWWWCASE_PROTICELLI_DATABASE", "")
engine = sqla.create_engine(database_desc, pool_recycle=3600, pool_size=4, max_overflow=4, pool_pre_ping=True)
metadata = sqla.MetaData()

users = sqla.Table('users', metadata,
    sqla.Column('user_id', sqla.Integer, primary_key=True),
    sqla.Column('username', sqla.String(50), nullable=False, unique=True),
    sqla.Column('password', sqla.String(255), nullable=False),
    sqla.Column('settings', sqla.String(1000), nullable=False),
)
queue = sqla.Table('queue', metadata,
    sqla.Column('run_id', sqla.Integer, primary_key=True),
    sqla.Column('username', sqla.String(50), nullable=False),
    sqla.Column('project_path', sqla.String(1024), nullable=False),
    sqla.Column('run_code', sqla.String(4096), nullable=False),
    sqla.Column('status', sqla.Integer, nullable=False),
    sqla.Column('queued_time', sqla.Integer, nullable=False),
    sqla.Column('start_time', sqla.Integer, nullable=True),
)
queue_status_queued = 1
queue_status_started = 2
