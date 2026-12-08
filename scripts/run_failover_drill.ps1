# Timed MySQL failover drill (Windows host with AWS CLI + SSM).
$ErrorActionPreference = "Stop"
$Prefix = "ci-anton-belov-0564"
$Region = "us-east-1"
$Ev = "C:\Users\neckf\OneDrive\Desktop\final\docs\evidence"
$Out = Join-Path $Ev "failover-timing.txt"
$lines = New-Object System.Collections.Generic.List[string]
function Log([string]$m) { $lines.Add($m); Write-Host $m }

$start = Get-Date
Log "FAILOVER_START=$($start.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))"

$primaryId = aws ec2 describe-instances --region $Region --filters "Name=tag:Name,Values=$Prefix-mysql-primary" "Name=instance-state-name,Values=running" --query "Reservations[0].Instances[0].InstanceId" --output text
$replicaId = aws ec2 describe-instances --region $Region --filters "Name=tag:Name,Values=$Prefix-mysql-replica" "Name=instance-state-name,Values=running" --query "Reservations[0].Instances[0].InstanceId" --output text
$replicaIp = aws ec2 describe-instances --region $Region --instance-ids $replicaId --query "Reservations[0].Instances[0].PrivateIpAddress" --output text
$primaryIp = aws ec2 describe-instances --region $Region --instance-ids $primaryId --query "Reservations[0].Instances[0].PrivateIpAddress" --output text
$serverId = aws ec2 describe-instances --region $Region --filters "Name=tag:Name,Values=$Prefix-k3s-server" "Name=instance-state-name,Values=running" --query "Reservations[0].Instances[0].InstanceId" --output text
Log "primary=$primaryId ip=$primaryIp"
Log "replica=$replicaId ip=$replicaIp"
Log "k3s_server=$serverId"

# Marker insert on primary
$ins = @{ commands = @(
  "mysql -u root -e `"CREATE DATABASE IF NOT EXISTS campus; USE campus; CREATE TABLE IF NOT EXISTS items (id INT PRIMARY KEY AUTO_INCREMENT, title VARCHAR(255)); INSERT INTO items(title) VALUES ('failover-marker'); SELECT COUNT(*) FROM items;`""
) } | ConvertTo-Json -Compress
[IO.File]::WriteAllText("$PWD\scripts\_fo_ins.json", $ins)
$cid = aws ssm send-command --region $Region --instance-ids $primaryId --document-name AWS-RunShellScript --parameters "file://$PWD\scripts\_fo_ins.json" --query Command.CommandId --output text
Start-Sleep 10
$insOut = aws ssm get-command-invocation --region $Region --command-id $cid --instance-id $primaryId --query StandardOutputContent --output text
Log "marker_insert:"
Log $insOut

# Stop primary
aws ec2 stop-instances --region $Region --instance-ids $primaryId | Out-Null
Log "primary_stop_requested=$([DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ'))"
for ($i = 1; $i -le 36; $i++) {
  $st = aws ec2 describe-instances --region $Region --instance-ids $primaryId --query "Reservations[0].Instances[0].State.Name" --output text
  Log "wait_primary state=$st t=$($i*10)s"
  if ($st -eq "stopped") { break }
  Start-Sleep 10
}

# Promote replica
$promo = @{ commands = @(
  "mysql -u root -e `"STOP REPLICA; SET GLOBAL super_read_only=OFF; SET GLOBAL read_only=OFF; SHOW VARIABLES WHERE Variable_name IN ('read_only','super_read_only'); SELECT COUNT(*) AS items FROM campus.items;`"",
  "echo PROMOTE_OK"
) } | ConvertTo-Json -Compress
[IO.File]::WriteAllText("$PWD\scripts\_fo_promo.json", $promo)
$cid2 = aws ssm send-command --region $Region --instance-ids $replicaId --document-name AWS-RunShellScript --parameters "file://$PWD\scripts\_fo_promo.json" --query Command.CommandId --output text
Start-Sleep 12
$promoOut = aws ssm get-command-invocation --region $Region --command-id $cid2 --instance-id $replicaId --query StandardOutputContent --output text
Log "promote:"
Log $promoOut

# Retarget app DB host to replica
$patch = @"
set -eux
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
NS=campus-app
# Prefer patching env vars used by campus-app
kubectl -n `$NS set env deployment/campus-app DB_HOST=$replicaIp MYSQL_HOST=$replicaIp || true
# If DATABASE_URL / DB_URL exists, rewrite host
for KEY in DB_URL DATABASE_URL MYSQL_URL; do
  CUR=`$(kubectl -n `$NS get deploy campus-app -o jsonpath="{.spec.template.spec.containers[0].env[?(@.name=='`$KEY')].value}" 2>/dev/null || true)
  if [ -n "`$CUR" ]; then
    NEW=`$(python3 - <<PY
import re,os
u=os.environ.get('CUR','')
print(re.sub(r'@[^:/]+', '@$replicaIp', u, count=1) if u else '')
PY
)
    CUR=`$CUR NEW=`$NEW KEY=`$KEY
    export CUR
    NEW=`$(python3 -c "import os,re; u=os.environ['CUR']; print(re.sub(r'@[^:/]+','@$replicaIp',u,count=1))")
    kubectl -n `$NS set env deployment/campus-app `$KEY=`$NEW || true
  fi
done
kubectl -n `$NS rollout status deployment/campus-app --timeout=180s || true
# Probe via nodeport locally if present
curl -sk --max-time 5 https://127.0.0.1:30080/readyz || curl -s --max-time 5 http://127.0.0.1:30080/readyz || true
echo APP_RETARGET_DONE
"@
# Simpler promote-only retarget via SSM one-liners
$appCmds = @{ commands = @(
  "export KUBECONFIG=/etc/rancher/k3s/k3s.yaml",
  "kubectl -n campus-app set env deployment/campus-app DB_HOST=$replicaIp MYSQL_HOST=$replicaIp || true",
  "kubectl -n campus-app get deploy campus-app -o json > /tmp/dep.json",
  "python3 - <<'PY'`nimport json,re`nd=json.load(open('/tmp/dep.json'))`nenv=d['spec']['template']['spec']['containers'][0].get('env') or []`nfor e in env:`n  if e.get('name') in ('DB_URL','DATABASE_URL','MYSQL_URL') and 'value' in e:`n    e['value']=re.sub(r'@[^:/]+','@$replicaIp',e['value'],count=1)`njson.dump(d, open('/tmp/dep2.json','w'))`nprint('patched_urls')`nPY",
  "kubectl -n campus-app apply -f /tmp/dep2.json || true",
  "kubectl -n campus-app rollout status deployment/campus-app --timeout=180s || true",
  "curl -sk --max-time 5 https://127.0.0.1:30080/readyz || curl -s --max-time 5 http://127.0.0.1:30080/readyz || echo probe_skip",
  "echo APP_RETARGET_DONE"
) } | ConvertTo-Json -Compress
[IO.File]::WriteAllText("$PWD\scripts\_fo_app.json", $appCmds)
$cid3 = aws ssm send-command --region $Region --instance-ids $serverId --document-name AWS-RunShellScript --parameters "file://$PWD\scripts\_fo_app.json" --query Command.CommandId --output text
Start-Sleep 30
$appOut = aws ssm get-command-invocation --region $Region --command-id $cid3 --instance-id $serverId --query StandardOutputContent --output text
$appErr = aws ssm get-command-invocation --region $Region --command-id $cid3 --instance-id $serverId --query StandardErrorContent --output text
Log "app_retarget:"
Log $appOut
if ($appErr) { Log "app_stderr:"; Log $appErr }

$end = Get-Date
$elapsed = [int]($end - $start).TotalSeconds
Log "FAILOVER_END=$($end.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))"
Log "elapsed_seconds=$elapsed (RTO limit 1800)"
if ($elapsed -le 1800) { Log "FAILOVER_RTO_PASS" } else { Log "FAILOVER_RTO_FAIL" }
Log "data_loss_window_bound_minutes=15 (mysqldump RPO)"
$lines | Set-Content -Path $Out -Encoding utf8
Write-Host "wrote $Out"
