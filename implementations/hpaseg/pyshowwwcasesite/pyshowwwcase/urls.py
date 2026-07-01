from django.urls import path
from . import views


urlpatterns = [
    path('', views.home, name='home'),
    path('home', views.home, name='home'),
    path('login', views.login_user, name='login_user'),
    path('logout', views.logout_user, name='logout_user'),
    path('change_password', views.change_password, name='change_password'),
    path('create_project', views.create_project, name='create_project'),
    path('run_project', views.run_project, name='run_project'),
    path('download_project', views.download_project, name='download_project'),
    path('show_project', views.show_project, name='show_project'),
    path('goto_file', views.goto_file, name='goto_file'),
    path('goto_parent', views.goto_parent, name='goto_parent'),
    path('upload_file', views.upload_file, name='upload_file'),
    path('download_file', views.download_file, name='download_file'),
    path('rename_file', views.rename_file, name='rename_file'),
    path('delete_file', views.delete_file, name='delete_file'),
    path('service_status', views.service_status, name='service_status'),
    path('start_run', views.start_run, name='start_run'),
    path('cancel_run', views.cancel_run, name='cancel_run'),
    path('media/<str:user>/<str:project>/<path:filename>', views.serve_image, name='serve_image'),
    path('viewer/<path:filename>', views.viewer, name='viewer')
]
