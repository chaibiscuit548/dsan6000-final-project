#!/usr/bin/env bash
# Start a Spark standalone cluster: master on this (dev) instance, N worker EC2 instances.
#   scripts/cluster_up.sh [N_WORKERS=4] [INSTANCE_TYPE=m5.large]
# The lab IAM policy denies anything above "large" (m5.xlarge, t3.xlarge: UnauthorizedOperation).
# Workers use this instance's AMI, subnet, security group (it already allows all traffic between
# its own members) and LabInstanceProfile (so they can read/write S3). Each worker installs
# Java 21 and Spark 4.1.4 at boot, then registers with the master.
# Root volumes are 40 GB: the AMI default of 8 GB filled up with shuffle files on the first run.
# Tear down with scripts/cluster_down.sh — workers are billed until terminated.
set -euo pipefail
N="${1:-4}"
TYPE="${2:-m5.large}"
SPARK_VER=4.1.4
SPARK_DIR="spark-${SPARK_VER}-bin-hadoop3"
SPARK_HOME="$HOME/$SPARK_DIR"
BUCKET=dsan6000-bm1262
TGZ_KEY="shelter-lakehouse/artifacts/${SPARK_DIR}.tgz"

imds() { curl -s -H "X-aws-ec2-metadata-token: $(curl -s -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')" "http://169.254.169.254/latest/meta-data/$1"; }
SELF_ID=$(imds instance-id)
MASTER_IP=$(imds local-ipv4)
read -r AMI KEY SUBNET SG < <(aws ec2 describe-instances --instance-ids "$SELF_ID" \
  --query 'Reservations[0].Instances[0].[ImageId,KeyName,SubnetId,SecurityGroups[0].GroupId]' --output text)

# 1. Spark tarball in S3 so workers download it in-region (fast) through a short-lived URL.
aws s3 ls "s3://$BUCKET/$TGZ_KEY" >/dev/null || aws s3 cp "$HOME/${SPARK_DIR}.tgz" "s3://$BUCKET/$TGZ_KEY"
TGZ_URL=$(aws s3 presign "s3://$BUCKET/$TGZ_KEY" --expires-in 7200)

# 2. Master on this instance.
"$SPARK_HOME/sbin/start-master.sh" --host "$MASTER_IP"
echo "master: spark://$MASTER_IP:7077   UI: http://$MASTER_IP:8080"

# 3. Workers.
USER_DATA=$(cat <<EOF
#!/bin/bash
set -eux
apt-get update -y && apt-get install -y openjdk-21-jre-headless
cd /home/ubuntu
curl -sSL "$TGZ_URL" -o spark.tgz && tar xzf spark.tgz && rm spark.tgz && chown -R ubuntu:ubuntu $SPARK_DIR
MEM_GB=\$(( \$(awk '/MemTotal/ {print int(\$2/1048576)}' /proc/meminfo) - 1 ))
sudo -u ubuntu /home/ubuntu/$SPARK_DIR/sbin/start-worker.sh spark://$MASTER_IP:7077 --memory \${MEM_GB}g
EOF
)
IDS=$(aws ec2 run-instances --image-id "$AMI" --count "$N" --instance-type "$TYPE" \
  --key-name "$KEY" --subnet-id "$SUBNET" --security-group-ids "$SG" \
  --iam-instance-profile Name=LabInstanceProfile \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=40,VolumeType=gp3,DeleteOnTermination=true}' \
  --user-data "$USER_DATA" \
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=bm1262-spark-worker},{Key=Project,Value=shelter-lakehouse}]" \
  --query 'Instances[].InstanceId' --output text)
echo "launched $N x $TYPE: $IDS"
echo "$IDS" > "$(dirname "$0")/../logs/cluster_workers.txt"

# 4. Wait for the workers to register with the master.
for _ in $(seq 60); do
  ALIVE=$(curl -s "http://$MASTER_IP:8080/json/" | python3 -c 'import json,sys; print(json.load(sys.stdin)["aliveworkers"])' 2>/dev/null || echo 0)
  echo "workers registered: $ALIVE/$N"
  [ "$ALIVE" -ge "$N" ] && break
  sleep 10
done
curl -s "http://$MASTER_IP:8080/json/" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("cluster:", d["aliveworkers"], "workers,", d["cores"], "cores,", d["memory"]//1024, "GB")'
echo "run:  MASTER=spark://$MASTER_IP:7077 scripts/run_lakehouse.sh --tag '$N x $TYPE'"
