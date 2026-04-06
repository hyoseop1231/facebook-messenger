#!/bin/bash
# Facebook Messenger periodic synchronization entrypoint.
#
# Cron: 0 */12 * * * ~/Development/facebook-messenger/scripts/periodic_sync.sh
#
# Actual operational logic (CDP check/ensure-tab + hard-fail sync-safe)
# lives in scripts/messenger_ops.sh.

set -euo pipefail

PROJECT_DIR="$HOME/Development/facebook-messenger"
cd "$PROJECT_DIR"

exec "$PROJECT_DIR/scripts/messenger_ops.sh" sync-safe
