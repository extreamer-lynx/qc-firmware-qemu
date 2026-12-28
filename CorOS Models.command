#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
export QC_WIFI=off
export QC_MODELREPO="${QC_MODELREPO:-$PWD/ModelRepo-4.0.1.xml}"
# Rebuild only the guest adapters if they are missing or out of date.
for source in build-libraries.sh build-dsp-simulator.sh dsp-simulator.c peripherals.c \
              local-catalog.h sharc-state.h uio-sim.h; do
    if [ ! -s qc-uio-armhf.so ] || [ ! -s qc-peripherals-armhf.so ] ||
       [ "$source" -nt qc-uio-armhf.so ] || [ peripherals.c -nt qc-peripherals-armhf.so ]; then
        sh build-libraries.sh
        break
    fi
done
exec ./run-coros.sh uio
