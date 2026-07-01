from django.http import HttpResponse, FileResponse
from django.shortcuts import render, redirect
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, authenticate
from django.contrib.auth import login, logout

import csv
from functools import wraps
from hashlib import sha256
import numpy as np
import PIL.Image
import os
import re
import ipaddress
import shutil
import sqlalchemy as sqla
import tempfile
from zipfile import ZipFile

import time
import datetime
import pyshowwwcase.database as database
from pyshowwwcase.forms import *


PIL.Image.MAX_IMAGE_PIXELS = 10000000000
pattern_dir = re.compile('^[\s\da-zA-Z+@&_-]*$')
pattern_file = re.compile('^[\s\da-zA-Z+@.&_-]*$')


def send_error_msg(request, error_msg):
    request.session['error_msg'] = error_msg
    return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')


def get_client_ip(request):
    # Return a validated client IP string, or None. Only trust values set by our own reverse
    # proxy: X-Real-IP (nginx overwrites it with the real peer) or the RIGHTMOST X-Forwarded-For
    # entry (the one nginx appends). The leftmost X-Forwarded-For entries are client-supplied and
    # spoofable -- a guest must never be able to choose their own id, which would create an
    # arbitrarily named home folder. REMOTE_ADDR is the last-resort socket peer. Any candidate
    # that is not a valid IPv4/IPv6 address is rejected.
    candidates = [request.META.get('HTTP_X_REAL_IP')]
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        candidates.append(x_forwarded_for.split(',')[-1])
    candidates.append(request.META.get('REMOTE_ADDR'))
    for candidate in candidates:
        if candidate:
            try:
                return str(ipaddress.ip_address(candidate.strip()))
            except ValueError:
                continue
    return None


def safe_path(base, relative):
    """Join `relative` onto `base` and return the real path only if it stays inside `base`.

    Defends against directory traversal ('..'), absolute-path injection (os.path.join
    discards `base` when `relative` is absolute) and symlink escape. Returns None otherwise.
    """
    base_real = os.path.realpath(base)
    target = os.path.realpath(os.path.join(base_real, relative))
    if target == base_real or target.startswith(base_real + os.sep):
        return target
    return None


def require_session(view):
    """Bounce to home if the session hasn't been initialized yet (fresh deep-link or expired
    session), since home() is what populates session_id / home_directory / current_path."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not all(k in request.session for k in ('session_id', 'home_directory', 'current_path')):
            return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
        return view(request, *args, **kwargs)
    return wrapper


def image_exceeds(file_path, max_img_size):
    if max_img_size <= 0:
        return False
    try:
        with PIL.Image.open(file_path) as img:
            width, height = img.size
            return width > max_img_size or height > max_img_size
    except Exception:
        # Not an image (or unreadable) -> nothing to enforce here
        return False


def goto_current_dir(request):
    if request.session['current_path'] == request.session['home_directory']:
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
    else:
        current_dir = request.session['current_path'][request.session['current_path'].rfind('/') + 1:]
        request.session['current_path'] = request.session['current_path'][:request.session['current_path'].rfind('/')]
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase/goto_file?name=' + current_dir)


def login_user(request):
    if request.user.is_authenticated:
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
    if request.method == 'GET':
        form = AuthenticationForm()
        context = {'form': form}
        return render(request, 'pyshowwwcase/login.html', context)
    if request.method == 'POST':
        form = AuthenticationForm(request=request, data=request.POST)

        username = request.POST.get('username', '')
        password = request.POST.get('password', '')
        user = authenticate(request=request, username=username, password=password)
        if user is not None:
            login(request, user)
            request.session.set_expiry(3600)
            return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
        else:
            if username in settings.DEMO_USERLIST:
                request.session['demo'] = username
                print('User access as demo')
                return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
            else:
                print('User not found')
        context = {'form': form}
        return render(request, 'pyshowwwcase/login.html', context)


def logout_user(request):
    user = request.user
    not_anonymous = user.is_authenticated
    logout(request)
    if (not_anonymous):
        user.delete()
    if 'demo' in request.session:
        del request.session['demo']
    if 'error_msg' in request.session:
        del request.session['error_msg']
    form = AuthenticationForm()
    context = {'form': form}
    return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase/login')


@login_required
def change_password(request):
    if request.method == 'GET':
        form = ChangePasswordForm(initial={'password': '', 'password_r': ''})
        context = {'form': form}
        return render(request, 'pyshowwwcase/change_password.html', context)
    if request.method == 'POST':
        form = ChangePasswordForm(request.POST)
        if form.is_valid():
            user_id = request.user.user_id
            password = form.cleaned_data.get('password')

            conn = database.engine.connect()
            try:
                sql = database.users.update().values(password=sha256(password.encode('utf-8')).hexdigest()).where(database.users.c.user_id == user_id)
                conn.execute(sql)
            finally:
                conn.close()

            return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
        else:
            context = {'form': form}
            return render(request, 'pyshowwwcase/change_password.html', context)


def home(request):
    request.session['permissions'] = []
    request.session['settings'] = {}
    request.session['project_name'] = ""

    context = {}
    if request.user.is_authenticated:
        request.session['session_id'] = request.user.get_username()
        request.session['home_directory'] = settings.BASE_DIRECTORY + request.user.get_username()
    else:
        if 'demo' in request.session:
            guest_id = request.session['demo']
            request.session['session_id'] = guest_id
            request.session['home_directory'] = settings.BASE_DIRECTORY + str(guest_id)
        else:
            if not settings.ALLOW_GUESTS:
                return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase/login')

            guest_id = get_client_ip(request)
            if not guest_id:
                # No trustworthy client IP -> refuse guest access rather than create an arbitrarily named folder
                return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase/login')
            request.session['session_id'] = guest_id
            request.session['home_directory'] = settings.BASE_DIRECTORY + str(guest_id)

    request.session['current_path'] = request.session['home_directory']
    try:
        os.mkdir(request.session["home_directory"])
    except OSError as error:
        print('>>> User already has a home directory', flush=True)

    if 'error_msg' in request.session and request.session['error_msg'] != "":
        context["error_msg"] = request.session['error_msg']
        del request.session['error_msg']

    context["files"] = []
    for file in sorted(os.listdir(request.session['home_directory'])):
        if os.path.isdir(request.session['home_directory'] + '/' + file):
            file_desc = {}
            file_desc["name"] = os.path.basename(file)
            file_desc["path"] = os.path.basename(file)
            file_desc["type"] = "project"
            context["files"].append(file_desc)

    return render(request, 'pyshowwwcase/home.html', context)


@require_session
def create_project(request):
    if request.method == 'GET':
        max_projects = settings.USER_PROJECT_MAX if request.user.is_authenticated else settings.GUEST_PROJECT_MAX
        if max_projects > 0 and len(os.listdir(request.session['home_directory'])) >= max_projects:
            return send_error_msg(request, "You have reached your maximum number of projects")

        form = ChangeNameForm(initial={'name': ''})
        context = {'form': form}
        return render(request, 'pyshowwwcase/create_project.html', context)
    if request.method == 'POST':
        form = ChangeNameForm(request.POST)
        if form.is_valid():
            username = request.session['session_id']
            name = form.cleaned_data.get('name')

            try:
                os.mkdir(request.session["home_directory"] + '/' + name)
            except OSError as error:
                print('>>> User already has the ' + name + ' project directory', flush=True)

            return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
        else:
            context = {'form': form}
            return render(request, 'pyshowwwcase/create_project.html', context)


@require_session
def run_project(request):
    if 'demo' in request.session:
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')

    current_name = str(request.GET.get('name', ""))
    if re.match(pattern_dir, current_name) and os.path.isdir(request.session["home_directory"] + '/' + current_name):
        form = RunForm(initial={'project': current_name})
        context = {'form': form}
        return render(request, 'pyshowwwcase/run.html', context)

    return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')


@require_session
def download_project(request):
    current_name = str(request.GET.get('name', ""))
    if re.match(pattern_dir, current_name) and os.path.isdir(request.session["home_directory"] + '/' + current_name):
        if not current_name.endswith(".zip"):
            tmp_dir = tempfile.mkdtemp(dir=settings.FILES_ROOT)
            try:
                tmp_zip = shutil.make_archive(os.path.join(tmp_dir, settings.OUTPUT_FILE), 'zip', request.session["home_directory"], current_name)
                with open(tmp_zip, 'rb') as fh:
                    response = HttpResponse(fh.read(), content_type="application/zip")
                    response['Content-Disposition'] = 'inline; filename=' + settings.OUTPUT_FILE + '.zip'
                    return response
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')


@require_session
def goto_file(request):
    current_name = str(request.GET.get('name', ""))
    if current_name == "":
        return goto_current_dir(request)
    if re.match(pattern_file, current_name):
        filename = request.session['current_path'] + '/' + current_name
        if re.match(pattern_dir, current_name) and os.path.isdir(filename):
            parent = request.session['current_path']
            request.session['current_path'] = filename
            context = {}
            context["files"] = []
            context["files"].append({ "name" : "", "path" : parent, "type" : "parent"})
            for file in sorted(os.listdir(request.session['current_path'])):
                file_desc = {}
                file_desc["name"] = os.path.basename(file)
                file_desc["path"] = os.path.basename(request.session['current_path'] + '/' + file)
                if not file.endswith(".zip"):
                    if os.path.isdir(request.session['current_path'] + '/' + file):
                        file_desc["type"] = "directory"
                    else:
                        file_desc["type"] = "file"
                    context["files"].append(file_desc)
            return render(request, 'pyshowwwcase/files.html', context)
        else:
            if filename.endswith("index.html"):
                # The file browser serves index.html from the goto_file URL, so a <base href>
                # is injected to keep the web export's relative links resolving against the
                # export dir. Done on the response only - the file on disk is never mutated.
                with open(filename, 'r') as file:
                    web_content = file.read()
                if web_content.find("<base href=") < 0:
                    project_name = request.session['current_path'].replace(request.session['home_directory'] + '/', '').split('/')[0]
                    base_tag = '<base href="https://lundberglab.stanford.edu/pyshowwwcase/hpaseg/pyshowwwcase/media/' + request.session['session_id'] + '/' + project_name + '/web/">\n'
                    # Insert inside <head> (just after the opening tag); fall back to before <meta charset=, else prepend
                    insert_at = 0
                    head_pos = web_content.lower().find('<head')
                    if head_pos >= 0:
                        gt = web_content.find('>', head_pos)
                        if gt >= 0:
                            insert_at = gt + 1
                    else:
                        meta_pos = web_content.find('<meta charset=')
                        if meta_pos >= 0:
                            insert_at = meta_pos
                    web_content = web_content[:insert_at] + base_tag + web_content[insert_at:]
                return HttpResponse(web_content, content_type='text/html')
            response = FileResponse(open(filename, 'rb'))
            return response
    return HttpResponse(status=404)


def serve_image(request, user, project, filename):
    if 'session_id' not in request.session or 'home_directory' not in request.session:
        return HttpResponse(status=404)
    if request.session['session_id'] == user and re.match(pattern_dir, project) and os.path.isdir(request.session["home_directory"] + '/' + project):
        filepath = safe_path(request.session["home_directory"] + '/' + project + '/' + settings.SHOW_DIRECTORY, filename)
        if filepath and os.path.isfile(filepath):
            return FileResponse(open(filepath, 'rb'))

    return HttpResponse(status=404)


@require_session
def goto_parent(request):
    if request.session['current_path'] == request.session['home_directory']:
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
    else:
        request.session['current_path'] = request.session['current_path'][:request.session['current_path'].rfind('/')]
        if request.session['current_path'] == request.session['home_directory']:
            return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
        else:
            return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase/goto_file?name=')


@require_session
def upload_file(request):
    if 'demo' in request.session:
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')

    if request.method == 'GET':
        max_files = settings.USER_FILES_MAX if request.user.is_authenticated else settings.GUEST_FILES_MAX
        if max_files > 0 and len(os.listdir(request.session['current_path'])) >= max_files:
            return send_error_msg(request, "You have reached your maximum number of files per project")

        form = UploadFileForm(initial={'extract': True})
        context = {'form': form}
        return render(request, 'pyshowwwcase/upload_file.html', context)
    if request.method == 'POST':
        form = UploadFileForm(request.POST, request.FILES)
        filename = request.FILES['file'].name
        extract = request.POST.get("extract", False)
        if re.match(pattern_file, filename):
            fd, filepath = tempfile.mkstemp(dir=settings.FILES_ROOT)
            with os.fdopen(fd, 'wb') as destination:
                for chunk in request.FILES['file'].chunks():
                    destination.write(chunk)

            max_files = settings.USER_FILES_MAX if request.user.is_authenticated else settings.GUEST_FILES_MAX
            max_file_size = settings.USER_FILES_MAX_SIZE if request.user.is_authenticated else settings.GUEST_FILES_MAX_SIZE
            max_img_size = settings.USER_IMAGE_MAX_SIZE if request.user.is_authenticated else settings.GUEST_IMAGE_MAX_SIZE
            allow_zip_file = settings.USER_ALLOW_ZIP_FILE if request.user.is_authenticated else False
            if max_file_size > 0 and (os.stat(filepath).st_size / (1024 * 1024)) > max_file_size:
                os.remove(filepath)
                return send_error_msg(request, "The uploaded file is bigger than your allowed maximum of " + str(max_file_size) + "MB")
            if image_exceeds(filepath, max_img_size):
                os.remove(filepath)
                return send_error_msg(request, "The uploaded image has a bigger resolution than your allowed maximum of " + str(max_img_size) + "x" + str(max_img_size))
            if filename.endswith('.zip') and not allow_zip_file:
                os.remove(filepath)
                return send_error_msg(request, "You are not allowed to upload zip files")

            if request.user.is_authenticated and filename.endswith('.zip') and extract:
                # Validate the archive against the same limits as direct uploads, then extract
                # to a staging dir so any violation leaves nothing behind (all-or-nothing).
                staging = None
                try:
                    with ZipFile(filepath) as zObject:
                        members = [zi for zi in zObject.infolist() if not zi.is_dir()]
                        # Count: files already in the project + members about to be added
                        existing_count = len(os.listdir(request.session['current_path']))
                        if max_files > 0 and existing_count + len(members) > max_files:
                            os.remove(filepath)
                            return send_error_msg(request, "Extracting this file would exceed your maximum of " + str(max_files) + " files per project")
                        # Total uncompressed size, read from metadata before writing any byte (zip-bomb guard)
                        total_size = sum(zi.file_size for zi in members) / (1024 * 1024)
                        if max_file_size > 0 and total_size > max_file_size:
                            os.remove(filepath)
                            return send_error_msg(request, "The extracted contents are bigger than your allowed maximum of " + str(max_file_size) + "MB")
                        staging = tempfile.mkdtemp(dir=settings.FILES_ROOT)
                        zObject.extractall(path=staging)
                    os.remove(filepath)
                    # Resolution check on every extracted file before committing
                    if max_img_size > 0:
                        for root, _dirs, fnames in os.walk(staging):
                            for f in fnames:
                                if image_exceeds(os.path.join(root, f), max_img_size):
                                    shutil.rmtree(staging)
                                    return send_error_msg(request, "An extracted image has a bigger resolution than your allowed maximum of " + str(max_img_size) + "x" + str(max_img_size))
                    # Commit: move the staged tree into the project, preserving its structure
                    for root, _dirs, fnames in os.walk(staging):
                        rel = os.path.relpath(root, staging)
                        dest_dir = request.session['current_path'] if rel == '.' else os.path.join(request.session['current_path'], rel)
                        os.makedirs(dest_dir, exist_ok=True)
                        for f in fnames:
                            shutil.move(os.path.join(root, f), os.path.join(dest_dir, f))
                    shutil.rmtree(staging)
                except Exception as error:
                    if os.path.exists(filepath):
                        os.remove(filepath)
                    if staging and os.path.exists(staging):
                        shutil.rmtree(staging)
                    return send_error_msg(request, "The uploaded file could not be extracted")
            else:
                shutil.move(filepath, request.session['current_path'] + '/' + filename)
        else:
            print(form._errors)

    return goto_current_dir(request)


@require_session
def download_file(request):
    current_name = str(request.GET.get('name', ""))
    is_directory = os.path.isdir(request.session['current_path'] + '/' + current_name)
    if (not is_directory and re.match(pattern_file, current_name)) or (is_directory and re.match(pattern_dir, current_name)):
        tmp_dir = tempfile.mkdtemp(dir=settings.FILES_ROOT)
        try:
            tmp_zip = shutil.make_archive(os.path.join(tmp_dir, current_name), 'zip', request.session['current_path'], current_name)
            with open(tmp_zip, 'rb') as fh:
                response = HttpResponse(fh.read(), content_type="application/zip")
                response['Content-Disposition'] = 'inline; filename=' + current_name + '.zip'
                return response
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')


@require_session
def rename_file(request):
    if 'demo' in request.session:
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')

    if request.method == 'GET':
        current_name = str(request.GET.get('name', ""))
        if re.match(pattern_file, current_name):
            request.session['previous_name'] = current_name
            form = ChangeNameForm(initial={'name': current_name})
            context = {'form': form}
            return render(request, 'pyshowwwcase/rename_file.html', context)
    if request.method == 'POST':
        form = ChangeNameForm(request.POST)
        if form.is_valid():
            name = form.cleaned_data.get('name')
            is_directory = os.path.isdir(request.session['current_path'] + '/' + request.session['previous_name'])
            if (not is_directory and re.match(pattern_file, name)) or (is_directory and re.match(pattern_dir, name)):
                os.rename(request.session['current_path'] + '/' + request.session['previous_name'], request.session['current_path'] + '/' + name)
                return goto_current_dir(request)
    context = {'form': form}
    return render(request, 'pyshowwwcase/rename_file.html', context)


@require_session
def delete_file(request):
    if 'demo' in request.session:
        return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')

    current_name = str(request.GET.get('name', ""))
    is_directory = os.path.isdir(request.session['current_path'] + '/' + current_name)
    if (not is_directory and re.match(pattern_file, current_name)) or (is_directory and re.match(pattern_dir, current_name)):
        filename = request.session['current_path'] + '/' + current_name
        if is_directory:
            shutil.rmtree(filename)
        else:
            os.remove(filename)

    return goto_current_dir(request)


def service_status(request):
    conn = database.engine.connect()
    try:
        sql = sqla.select(database.queue.c.run_id, database.queue.c.project_path, database.queue.c.username, database.queue.c.status, database.queue.c.queued_time, database.queue.c.start_time).order_by(database.queue.c.status.desc(), database.queue.c.queued_time.asc())
        rows = conn.execute(sql).fetchall()
    finally:
        conn.close()

    if rows:
        context = {}
        context["runs"] = []
        for curr_run in rows:
            run_desc = {}
            run_desc["run_id"] = curr_run[0]
            run_desc["project"] = os.path.basename(curr_run[1])
            run_desc["username"] = curr_run[2]
            run_desc["status"] = int(curr_run[3])
            run_desc["queued_time"] = datetime.datetime.fromtimestamp(curr_run[4]).strftime("%m/%d/%Y %H:%M:%S")
            if curr_run[5]:
                run_desc["start_time"] = datetime.datetime.fromtimestamp(curr_run[5]).strftime("%m/%d/%Y %H:%M:%S")
            context["runs"].append(run_desc)

        return render(request, 'pyshowwwcase/queue.html', context)

    return HttpResponse(status=204)


def cancel_run(request):
    if 'session_id' not in request.session:
        return HttpResponse(status=400)
    if request.method == 'GET':
        run_id = str(request.GET.get('run_id', ""))
        if not run_id.isdigit():
            return HttpResponse(status=400)
        run_id = int(run_id)

        conn = database.engine.connect()
        try:
            sql = database.sqla.select(database.queue.c.run_id).where(database.queue.c.run_id == run_id).where(database.queue.c.username == request.session['session_id']).where(database.queue.c.status == database.queue_status_queued)
            cancellable = conn.execute(sql).first()

            if cancellable is not None:
                sql = database.queue.delete().where(database.queue.c.run_id == run_id)
                conn.execute(sql)
                conn.commit()
        finally:
            conn.close()

    return HttpResponse(status=200)


# FROM HERE GOES THE CUSTOM CODE


@require_session
def show_project(request):
    current_name = str(request.GET.get('name', ""))
    if re.match(pattern_dir, current_name) and os.path.isdir(request.session["home_directory"] + '/' + current_name):
        request.session['project_name'] = current_name
        show_directory = request.session["home_directory"] + '/' + current_name + '/' + settings.SHOW_DIRECTORY
        if not os.path.exists(show_directory):
            os.mkdir(show_directory)
            for file in os.listdir(request.session["home_directory"] + '/' + current_name):
                file_path = request.session["home_directory"] + '/' + current_name + '/' + file
                if os.path.isdir(file_path):
                    continue
                img = PIL.Image.open(file_path)
                # Save as PNG (EllViewer/browsers only render JPG/PNG, not e.g. TIFF source files)
                scale_image(img, show_directory + '/orig_' + os.path.splitext(file)[0] + '.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/nuclei.jpg'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/nuclei.jpg')
                convert_image(img, show_directory + '/nuclei.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/protein.jpg'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/protein.jpg')
                convert_image(img, show_directory + '/protein.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/protein_low_mask_show.png'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/protein_low_mask_show.png')
                scale_image(img, show_directory + '/protein_low.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/protein_high_mask_show.png'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/protein_high_mask_show.png')
                scale_image(img, show_directory + '/protein_high.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/analysis/segmentation_mask_show.png'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/analysis/segmentation_mask_show.png')
                scale_image(img, show_directory + '/segmentation_mask_show.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/nuclei_blobs.png'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/nuclei_blobs.png')
                scale_image(img, show_directory + '/nuclei_blobs.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/analysis/segmentation_mask_binarized_low_show.png'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/analysis/segmentation_mask_binarized_low_show.png')
                scale_image(img, show_directory + '/segmentation_binarized_low.png')

            if os.path.exists(request.session["home_directory"] + '/' + current_name + '/output/analysis/segmentation_mask_binarized_high_show.png'):
                img = PIL.Image.open(request.session["home_directory"] + '/' + current_name + '/output/analysis/segmentation_mask_binarized_high_show.png')
                scale_image(img, show_directory + '/segmentation_binarized_high.png')

        # Build the EllViewer channel metadata from whatever layers exist.
        # Columns: uri,name,clip,transparency,color,default (see EllViewer README). transparency=1.0
        # makes black pixels transparent so channels overlay the base image; color tints greyscale masks.
        viewer_base = request.build_absolute_uri(settings.REDIRECT_BASE_URL + '/pyshowwwcase/viewer/').replace("http://", "https://")
        orig_layer = next((f for f in sorted(os.listdir(show_directory)) if f.startswith("orig_")), None)
        # Row order is EllViewer's stacking order: the first row is drawn at the bottom, the last
        # row on top. So base imagery goes first and the derived masks/overlays come last, giving
        # (top -> bottom) Segmentation, protein high/low, positive cells high/low, protein,
        # nuclei blobs, nuclei, image.
        layers = [
            # (filename, channel name, clip, transparency, color, default)
            (orig_layer,                        "Image",                 "", "",    "",        "visible"),
            ("nuclei.png",                      "Nuclei",                "", "1.0", "#0000ff", "yes"),
            ("nuclei_blobs.png",                "Nuclei blobs",          "", "1.0", "#00ffff", "yes"),
            ("protein.png",                     "Protein",               "", "1.0", "#ff00ff", "yes"),
            ("segmentation_binarized_low.png",  "Positive cells (low)",  "", "1.0", "#ffa500", "yes"),
            ("segmentation_binarized_high.png", "Positive cells (high)", "", "1.0", "#ff0000", "yes"),
            ("protein_low.png",                 "Protein low score",     "", "1.0", "#ffa500", "yes"),
            ("protein_high.png",                "Protein high score",    "", "1.0", "#ff0000", "yes"),
            ("segmentation_mask_show.png",      "Segmentation",          "", "1.0", "#00ff00", "visible"),
        ]
        with open(show_directory + '/metadata.csv', 'w', newline='') as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(["uri", "name", "clip", "transparency", "color", "default"])
            for filename, name, clip, transparency, color, default in layers:
                if filename and os.path.exists(show_directory + '/' + filename):
                    writer.writerow([viewer_base + filename, name, clip, transparency, color, default])

        # Open the result in EllViewer, pointing it at the metadata we just generated
        return redirect('https://lundberglab.stanford.edu/ellviewer/ellviewer.html?csv=' + viewer_base + 'metadata.csv')

    return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')


def viewer(request, filename):
    project_name = request.session.get('project_name', "")
    if not project_name or not re.match(pattern_dir, project_name):
        return HttpResponse(status=404)
    filepath = safe_path(request.session["home_directory"] + '/' + project_name + '/' + settings.SHOW_DIRECTORY, filename)
    if filepath and os.path.isfile(filepath):
        return FileResponse(open(filepath, 'rb'))
    return HttpResponse(status=404)


def scale_image(im, file_path):
    im.thumbnail((settings.SHOW_IMAGE_SIZE, settings.SHOW_IMAGE_SIZE))
    im.save(file_path)


def convert_image(np_img, file_path):
    # NOTE: assumes a single-channel (grayscale) source - the np.stack(...*4) below builds RGBA
    # from a 2-D array. A multi-channel (RGB) input would yield a 4-D array and break fromarray;
    # verify nuclei.jpg/protein.jpg are grayscale if this ever errors.
    np_img = np.asarray(np_img)
    vmin = np.amin(np_img)
    vmax = np.amax(np_img)
    if vmax > vmin:
        np_img = (np_img - vmin) / (vmax - vmin)
    else:
        # Constant image (e.g. a blank channel): avoid 0/0 -> NaN, emit a uniform frame
        np_img = np.zeros(np_img.shape)
    np_img = (np_img * 255).astype(np.uint8)
    np_img = np.stack((np_img, ) * 4, axis=-1)
    im = PIL.Image.fromarray(np_img)
    scale_image(im, file_path)


@require_session
def start_run(request):
    if request.method == 'POST':
        form = RunForm(request.POST)
        project = request.POST.get("project", "")
        payload = request.POST.get("payload", "")
        if re.match(pattern_dir, project) and os.path.isdir(request.session["home_directory"] + '/' + project) and ",###dir###," in payload:
            filepath = request.session["home_directory"] + '/' + project + '/' + settings.SHOW_DIRECTORY
            if os.path.exists(filepath):
                shutil.rmtree(filepath)
            run_rel = request.session['home_directory'].replace(settings.BASE_DIRECTORY, "") + "/" + project
            payload = payload.replace("###dir###", 'pyshowwwcase/hpaseg/' + run_rel)
            # ###img### prefixes an uploaded image with the in-container run directory; an external URL is left as-is
            if "###img###http" in payload:
                payload = payload.replace("###img###", "")
            else:
                payload = payload.replace("###img###", settings.RUN_DIRECTORY + run_rel + "/")

            conn = database.engine.connect()
            try:
                sql = database.sqla.select(database.sqla.func.count()).select_from(database.queue).where(database.queue.c.username == request.session['session_id'])
                run_count = conn.execute(sql).scalar()
                if (request.user.is_authenticated and (run_count < settings.USER_RUN_MAX or settings.USER_RUN_MAX == 0)) or ((not request.user.is_authenticated) and (run_count < settings.GUEST_RUN_MAX or settings.GUEST_RUN_MAX == 0)):
                    sql = database.queue.insert().values(username=request.session['session_id'], project_path=request.session["home_directory"] + '/' + project, run_code=payload, status=database.queue_status_queued, queued_time=int(time.time()))
                    result = conn.execute(sql)
                    conn.commit()
                    print('>>> Run ' + str(result.inserted_primary_key[0]) + ' scheduled in the queue', flush=True)
            finally:
                conn.close()

    return redirect(settings.REDIRECT_BASE_URL + '/pyshowwwcase')
