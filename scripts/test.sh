#!/usr/bin/env sh
# Command contract: test. The organizers' CI calls this; it delegates to make.
set -eu
make test
