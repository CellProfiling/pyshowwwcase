#!/bin/bash

# Prevent overlapping cron invocations: take a non-blocking exclusive lock and bail out
# if a previous launcher is still running, so a queued run can't be double-launched.
exec 9>"/data/hpaseg/.launcher.lock"
flock -n 9 || exit 0

i=0
while [ $i -lt 6 ]; do
  #PyShowwwcase HPAseg

  run_pyshowwwcase=1

  if docker ps | grep -q 'hpaseg-hpaseg'; then
    run_pyshowwwcase=0
    if [ ! -f "/data/hpaseg/RUNNING" ]; then
      touch "/data/hpaseg/RUNNING"
    fi
  else
    if [ -f "/data/hpaseg/RUNNING" ]; then
      rm "/data/hpaseg/RUNNING"
    fi
  fi

  if [ $run_pyshowwwcase -eq 1 ]; then
    if [ -f "/data/hpaseg/pyshowwwcase/batch.csv" ]; then
      mv "/data/hpaseg/pyshowwwcase/batch.csv" "/data/hpaseg/batch.csv"
      mv "/data/hpaseg/pyshowwwcase/run_id.txt" "/data/hpaseg/run_id.txt"
      cd /opt/hpaseg
      docker compose run -d hpaseg
      cd /opt
    fi
  fi

  sleep 9
  i=$(( i + 1 ))
done
