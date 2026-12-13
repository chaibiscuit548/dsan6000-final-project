#!/usr/bin/env bash
# Terminate the Spark worker instances started by cluster_up.sh (tag Project=shelter-lakehouse)
# and stop the master on this instance. Only instances with that tag are touched.
set -euo pipefail
IDS=$(aws ec2 describe-instances \
  --filters Name=tag:Project,Values=shelter-lakehouse Name=instance-state-name,Values=pending,running,stopping,stopped \
  --query 'Reservations[].Instances[].InstanceId' --output text)
if [ -n "$IDS" ]; then
  aws ec2 terminate-instances --instance-ids $IDS --query 'TerminatingInstances[].[InstanceId,CurrentState.Name]' --output text
else
  echo "no worker instances running"
fi
"$HOME/spark-4.1.4-bin-hadoop3/sbin/stop-master.sh" || true
