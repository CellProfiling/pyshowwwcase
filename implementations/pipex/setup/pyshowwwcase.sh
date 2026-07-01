#!/bin/bash

# Prevent overlapping cron invocations: take a non-blocking exclusive lock and bail out
# if a previous launcher is still running, so a queued run can't be double-launched.
exec 9>"/data/pipex/.launcher.lock"
flock -n 9 || exit 0

i=0
while [ $i -lt 6 ]; do
  #PyShowwwcase PIPEX

  run_pyshowwwcase=1

  if docker ps | grep -q 'pipex-pipex'; then
    run_pyshowwwcase=0
    if [ ! -f "/data/pipex/RUNNING" ]; then
      touch "/data/pipex/RUNNING"
    fi
  else
    if [ -f "/data/pipex/RUNNING" ]; then
      rm "/data/pipex/RUNNING"
    fi
  fi

  if [ $run_pyshowwwcase -eq 1 ]; then
    if [ -f "/data/pipex/pyshowwwcase/pipex_batch_list.txt" ]; then
      mv "/data/pipex/pyshowwwcase/pipex_batch_list.txt" "/data/pipex/pipex_batch_list.txt"
      mv "/data/pipex/pyshowwwcase/run_id.txt" "/data/pipex/run_id.txt"
      cd /opt/pipex
      docker compose run -d pipex
      cd /opt
    fi
  fi

  sleep 9
  i=$(( i + 1 ))
done
