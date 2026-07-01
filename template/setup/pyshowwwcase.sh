#!/bin/bash

# Prevent overlapping cron invocations: take a non-blocking exclusive lock and bail out
# if a previous launcher is still running, so a queued run can't be double-launched.
exec 9>"/data/template/.launcher.lock"
flock -n 9 || exit 0

i=0
while [ $i -lt 6 ]; do
  #PyShowwwcase template

  run_pyshowwwcase=1

  if docker ps | grep -q 'template-template'; then
    run_pyshowwwcase=0
    if [ ! -f "/data/template/RUNNING" ]; then
      touch "/data/template/RUNNING"
    fi
  else
    if [ -f "/data/template/RUNNING" ]; then
      rm "/data/template/RUNNING"
    fi
  fi

  if [ $run_pyshowwwcase -eq 1 ]; then
    if [ -f "/data/template/pyshowwwcase/arguments_file.txt" ]; then
      mv "/data/template/pyshowwwcase/arguments_file.txt" "/data/template/arguments_file.txt"
      mv "/data/template/pyshowwwcase/run_id.txt" "/data/template/run_id.txt"
      cd /opt/template
      docker compose run -d template
      cd /opt
    fi
  fi

  sleep 9
  i=$(( i + 1 ))
done
