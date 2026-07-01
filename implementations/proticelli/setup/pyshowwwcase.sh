#!/bin/bash

# Prevent overlapping cron invocations: take a non-blocking exclusive lock and bail out
# if a previous launcher is still running, so a queued run can't be double-launched.
exec 9>"/data/proticelli/.launcher.lock"
flock -n 9 || exit 0

i=0
while [ $i -lt 6 ]; do
  #PyShowwwcase proticelli

  run_pyshowwwcase=1

  if docker ps | grep -q 'proticelli-proticelli'; then
    run_pyshowwwcase=0
    if [ ! -f "/data/proticelli/RUNNING" ]; then
      touch "/data/proticelli/RUNNING"
    fi
  else
    if [ -f "/data/proticelli/RUNNING" ]; then
      rm "/data/proticelli/RUNNING"
    fi
  fi

  if [ $run_pyshowwwcase -eq 1 ]; then
    if [ -f "/data/proticelli/pyshowwwcase/proticelli_data.csv" ]; then
      mv "/data/proticelli/pyshowwwcase/proticelli_data.csv" "/data/proticelli/proticelli_data.csv"
      mv "/data/proticelli/pyshowwwcase/run_id.txt" "/data/proticelli/run_id.txt"
      cd /opt/proticelli
      docker compose run -d proticelli
      cd /opt
    fi
  fi

  sleep 9
  i=$(( i + 1 ))
done
