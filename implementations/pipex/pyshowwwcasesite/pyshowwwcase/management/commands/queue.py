from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
import pyshowwwcase.database as database

import datetime
import os
import shutil
import time


class Command(BaseCommand):
    def handle(self, *args, **options):
        with open(settings.FILES_ROOT + "/queue_log.txt", 'a', encoding='utf-8') as ql:
            ql.write('>>> Running queue...' + datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S") + '\n')
            conn = database.engine.connect()
            sql = database.sqla.select(database.queue.c.run_id).where(database.queue.c.status == database.queue_status_started)
            started = conn.execute(sql).first()

            if started is not None:
                run_data = started._mapping
                filepath = settings.FILES_ROOT + "/LAST_RUN_ID"
                if os.path.exists(filepath):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        run_id = f.read().strip()
                        if str(run_id) == str(run_data['run_id']):
                            sql = database.queue.delete().where(database.queue.c.run_id == run_data['run_id'])
                            conn.execute(sql)
                            conn.commit()
                            ql.write('>>>    Removing finished job ' + str(run_data['run_id']) + ' from the queue\n')
            else:
                sql = (database.sqla.select(database.queue.c.run_id, database.queue.c.project_path, database.queue.c.run_code).
                       where(database.queue.c.status == database.queue_status_queued).
                       order_by(database.queue.c.queued_time.asc()))
                queued = conn.execute(sql).first()
                if queued is not None:
                    run_data = queued._mapping
                    filepath = run_data['project_path'] + '/' + settings.OUTPUT_FILE + '.zip'
                    if os.path.exists(filepath):
                        os.remove(filepath)
                    filepath = run_data['project_path'] + '/' + settings.SHOW_DIRECTORY
                    if os.path.exists(filepath):
                        shutil.rmtree(filepath)
                    filepath = settings.FILES_ROOT + '/pyshowwwcase/' + settings.ARGS_FILE
                    with open(filepath, "w") as text_file:
                        text_file.write(str(run_data['run_code']))
                        text_file.close()
                    filepath = settings.FILES_ROOT + '/pyshowwwcase/' + settings.RUN_ID_FILE
                    with open(filepath, "w") as text_file:
                        text_file.write(str(run_data['run_id']))
                        text_file.close()
                    try:
                        sql = database.queue.update().values(status=database.queue_status_started, start_time=int(time.time())).where(database.queue.c.run_id == run_data['run_id'])
                        conn.execute(sql)
                        conn.commit()
                    except Exception as e:
                        ql.write('>>>    ' + str(e) + '\n')
                    ql.write('>>>    Changing job ' + str(run_data['run_id']) + ' status to started\n')

            conn.close()
            ql.close()
