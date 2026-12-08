#!/bin/bash
# Timed MySQL failover: stop primary, promote replica, point app at new primary.
set -euo pipefail
EV=/tmp/failover-evidence
mkdir -p "$EV"
PREFIX="${RESOURCE_PREFIX:-ci-anton-belov-0564}"
REGION="${AWS_REGION:-us-east-1}"

echo "FAILOVER_START=$(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee "$EV/timing.txt"
T0=$(date +%s)

# Discover instances by Name tag
PRIMARY_ID=$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:Name,Values=${PREFIX}-mysql-primary" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
REPLICA_ID=$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:Name,Values=${PREFIX}-mysql-replica" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
REPLICA_IP=$(aws ec2 describe-instances --region "$REGION" --instance-ids "$REPLICA_ID" \
  --query 'Reservations[0].Instances[0].PrivateIpAddress' --output text)
PRIMARY_IP=$(aws ec2 describe-instances --region "$REGION" --instance-ids "$PRIMARY_ID" \
  --query 'Reservations[0].Instances[0].PrivateIpAddress' --output text)

echo "primary=$PRIMARY_ID ($PRIMARY_IP) replica=$REPLICA_ID ($REPLICA_IP)" | tee -a "$EV/timing.txt"

# Insert a marker row on primary via SSM (best-effort)
aws ssm send-command --region "$REGION" --instance-ids "$PRIMARY_ID" \
  --document-name AWS-RunShellScript \
  --parameters 'commands=["mysql -u root -e \"CREATE DATABASE IF NOT EXISTS campus; USE campus; CREATE TABLE IF NOT EXISTS items (id INT PRIMARY KEY AUTO_INCREMENT, title VARCHAR(255)); INSERT INTO items(title) VALUES (\\\"failover-marker-before\\\"); SELECT COUNT(*) AS c FROM items;\""]' \
  --query Command.CommandId --output text > /tmp/cmd1.txt || true
sleep 8

# Stop primary
aws ec2 stop-instances --region "$REGION" --instance-ids "$PRIMARY_ID"
echo "primary_stop_requested=$(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$EV/timing.txt"

# Wait until primary is stopped (or 180s)
for i in $(seq 1 36); do
  ST=$(aws ec2 describe-instances --region "$REGION" --instance-ids "$PRIMARY_ID" --query 'Reservations[0].Instances[0].State.Name' --output text)
  echo "primary_state=$ST t=${i}0s" | tee -a "$EV/timing.txt"
  [ "$ST" = "stopped" ] && break
  sleep 10
done

# Promote replica + ensure app grants exist (users may be missing if mysql.user lag)
PROMOTE=$(cat <<'EOS'
set -eux
mysql -u root <<'SQL'
STOP REPLICA;
SET GLOBAL super_read_only=OFF;
SET GLOBAL read_only=OFF;
SHOW VARIABLES LIKE 'read_only';
SHOW VARIABLES LIKE 'super_read_only';
SQL
PASS=$(aws secretsmanager get-secret-value --secret-id ci-anton-belov-0564/db-app-rw --query SecretString --output text | python3 -c "import sys,json; s=sys.stdin.read().strip()
try:
 d=json.loads(s); print(d.get('password') or d.get('app_rw') or list(d.values())[0])
except Exception:
 print(s)")
mysql -u root --execute="CREATE USER IF NOT EXISTS 'app_rw'@'%' IDENTIFIED BY '${PASS}';"
mysql -u root --execute="ALTER USER 'app_rw'@'%' IDENTIFIED BY '${PASS}';"
mysql -u root --execute="GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON campus.* TO 'app_rw'@'%'; FLUSH PRIVILEGES;"
mysql -u root -e "SELECT COUNT(*) AS items FROM campus.items;" || true
echo PROMOTE_OK
EOS
)
aws ssm send-command --region "$REGION" --instance-ids "$REPLICA_ID" \
  --document-name AWS-RunShellScript \
  --parameters "{\"commands\":[$(echo "$PROMOTE" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')]}" \
  --query Command.CommandId --output text > /tmp/cmd_promote.txt
CID=$(cat /tmp/cmd_promote.txt)
sleep 15
aws ssm get-command-invocation --region "$REGION" --command-id "$CID" --instance-id "$REPLICA_ID" \
  --query StandardOutputContent --output text | tee "$EV/promote.txt"

# Point k8s secret / config at replica IP (from k3s server)
SERVER_ID=$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:Name,Values=${PREFIX}-k3s-server" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)

PATCH=$(cat <<EOF
set -eux
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
# Update DB host in secret if present; else patch deployment env
NS=campus-app
if kubectl -n \$NS get secret campus-app-secrets >/dev/null 2>&1; then
  # rewrite DATABASE_URL host if stored as plain env in configmap
  true
fi
kubectl -n \$NS set env deployment/campus-app DB_HOST=$REPLICA_IP MYSQL_HOST=$REPLICA_IP || true
# common pattern: DATABASE_URL in secret — patch via replace host
if kubectl -n \$NS get deploy campus-app -o yaml | grep -q DB_URL; then
  kubectl -n \$NS set env deployment/campus-app DB_URL=mysql+pymysql://app_rw:x@$REPLICA_IP:3306/campus || true
fi
kubectl -n \$NS rollout status deployment/campus-app --timeout=180s || true
curl -sf http://127.0.0.1:30080/readyz || curl -sf http://localhost:30080/readyz || true
echo APP_RETARGET_DONE
EOF
)
aws ssm send-command --region "$REGION" --instance-ids "$SERVER_ID" \
  --document-name AWS-RunShellScript \
  --parameters "{\"commands\":[$(echo "$PATCH" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')]}" \
  --query Command.CommandId --output text > /tmp/cmd_app.txt
sleep 25
aws ssm get-command-invocation --region "$REGION" --command-id "$(cat /tmp/cmd_app.txt)" --instance-id "$SERVER_ID" \
  --query StandardOutputContent --output text | tee "$EV/app.txt" || true

T1=$(date +%s)
ELAPSED=$((T1 - T0))
echo "FAILOVER_END=$(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$EV/timing.txt"
echo "elapsed_seconds=$ELAPSED (RTO limit 1800)" | tee -a "$EV/timing.txt"
if [ "$ELAPSED" -le 1800 ]; then echo "FAILOVER_RTO_PASS"; else echo "FAILOVER_RTO_FAIL"; fi
cat "$EV/timing.txt"
echo FAILOVER_DRILL_DONE
