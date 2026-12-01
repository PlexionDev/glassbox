#!/bin/sh
# CI shell for the self-hosted macOS runner (D-445): runs a workflow step's script in bash at normal scheduling priority.
#
# The runner service is started by a LaunchDaemon with ProcessType Background, so macOS puts every job in the Darwin
# background band: low CPU priority, efficiency cores only and throttled disk I/O. On a busy Mac that cut each job to a
# few percent of one core (pytest 2 h 50 min against about 15 min at normal priority; the funnel test file hours long),
# and jobs ran past their time limit. A process may leave the background band itself (setpriority with
# PRIO_DARWIN_PROCESS = 4, who 0, priority 0); children inherit it. Nothing else changes: same bash flags as the
# runner's default shell (--noprofile --norc -e -o pipefail), same environment, no sudo.
#
# Usage (workflow): defaults: run: shell: sh tools/ci/foreground.sh {0}
set -eu
exec /usr/bin/perl -e '
  my $before = getpriority(4, 0);
  setpriority(4, 0, 0) or die "foreground.sh: could not leave the background band: $!\n";
  printf STDERR "foreground.sh: Darwin background %d -> %d\n", $before, getpriority(4, 0);
  exec { $ARGV[0] } @ARGV or die "foreground.sh: exec $ARGV[0]: $!\n";
' /bin/bash --noprofile --norc -e -o pipefail "$@"
