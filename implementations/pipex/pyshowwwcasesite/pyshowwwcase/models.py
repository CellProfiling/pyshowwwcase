from django.db import models
from django.contrib.auth.models import BaseUserManager, AbstractBaseUser, PermissionsMixin


class CustomUserManager(BaseUserManager):
    def create_user(self, user_id, username, password, settings):
        user = self.model(user_id=user_id, username=username, settings=settings)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, user_id, username, password, settings):
        user = self.create_user(user_id=user_id, username=username, password=password, settings=settings)
        user_is_admin = True
        user.save(using=self._db)

        return user


class CustomUser(AbstractBaseUser, PermissionsMixin):
    user_id = models.IntegerField(default=0, unique=True)
    username = models.CharField(max_length=50, unique=True)
    settings = models.CharField(max_length=1000)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_admin = models.BooleanField(default=False)

    objects = CustomUserManager()

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = ['user_id', 'settings']

    def __str__(self):
        return self.username

    def has_perm(self, perm, obj=None):
        return True

    def has_module_perms(self, app_label):
        return True

    def update_info(self, user_id, username, password, settings):
        self.user_id = user_id
        self.username = username
        self.set_password(password)
        self.settings = settings
