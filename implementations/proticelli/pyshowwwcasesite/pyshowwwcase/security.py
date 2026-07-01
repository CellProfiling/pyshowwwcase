from django.contrib.auth.backends import BaseBackend
from pyshowwwcase.models import CustomUser
from hashlib import sha256
import sqlalchemy as sqla
import pyshowwwcase.database as database


class RESTBackend(BaseBackend):
    def authenticate(self, request, username=None, password=None):
        conn = database.engine.connect()
        try:
            sql = sqla.select(database.users.c.user_id, database.users.c.username, database.users.c.password, database.users.c.settings).where(database.users.c.username == username)
            user_row = conn.execute(sql).first()
        finally:
            conn.close()
        if user_row is not None:
            user_data = user_row._mapping
            if (sha256(password.encode('utf-8')).hexdigest() == user_data['password']):
                try:
                    user = CustomUser.objects.get(username=username)
                    user.update_info(user_data['user_id'], user_data['username'], user_data['password'], user_data['settings'])
                    user.save()
                except CustomUser.DoesNotExist:
                    CustomUser.objects.filter(user_id=user_data['user_id']).delete()
                    user = CustomUser.objects.create_user(user_data['user_id'], user_data['username'], user_data['password'], user_data['settings'])
                    user.is_staff = False
                    user.is_superuser = False
                    user.save()
                return user
        return None

    def get_user(self, username):
        try:
            return CustomUser.objects.get(pk=username)
        except CustomUser.DoesNotExist:
            return None
