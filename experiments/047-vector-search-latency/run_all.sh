#!/bin/sh
# Experiment 047: run every step in order, one engine at a time. Log goes next to the raw files.
set -x
py -3 -B -u measure.py pg 50000 && py -3 -B -u measure.py pg 50000 mix && py -3 -B -u measure.py pg 200000 && py -3 -B -u measure.py pg-lowmem 200000 \
 && py -3 -B -u measure.py es 50000 && py -3 -B -u measure.py es 50000 mix && py -3 -B -u measure.py es 200000 && py -3 -B -u measure.py clean
