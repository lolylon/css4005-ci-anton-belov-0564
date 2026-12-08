#!/usr/bin/env python3
"""Build PRESENTATION.pptx for the defense. Console excerpts are copied from docs/evidence/*.txt."""

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "evidence"
OUT = ROOT / "PRESENTATION.pptx"
PREFIX = "ci-anton-belov-0564"

FONT = "Calibri"
MONO = "Consolas"
TEXT = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x6B, 0x6B, 0x6B)
ACCENT = RGBColor(0x1F, 0x3A, 0x5F)
LINE = RGBColor(0xC8, 0xC8, 0xC8)
BAND = RGBColor(0xF3, 0xF4, 0xF6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
MARGIN = Inches(0.6)
TOP = Inches(1.6)
CONTENT_W = SLIDE_W - 2 * MARGIN


def style_runs(paragraph, size, bold=False, color=TEXT, font=FONT):
    for run in paragraph.runs:
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color


def add_text(slide, x, y, w, h, text, size=18, bold=False, color=TEXT, align=PP_ALIGN.LEFT, font=FONT):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    for i, line in enumerate(text if isinstance(text, list) else [text]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.alignment = align
        style_runs(p, size, bold, color, font)
    return box


def add_bullets(slide, x, y, w, h, items, size=18):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = item
        p.space_after = Pt(12)
        p.line_spacing = 1.05
        ppr = p._p.get_or_add_pPr()
        ppr.set("marL", str(Inches(0.28)))
        ppr.set("indent", str(-Inches(0.28)))
        bu_font = ppr.makeelement(qn("a:buFont"), {"typeface": "Arial"})
        bu_char = ppr.makeelement(qn("a:buChar"), {"char": "\u2022"})
        ppr.append(bu_font)
        ppr.append(bu_char)
        style_runs(p, size)
    return box


def console_height(lines, size):
    return Inches(0.32) + Pt(size * 1.34) * len(lines)


def console(slide, x, y, w, lines, size=12, caption=None, h=None):
    if caption:
        add_text(slide, x, y, w, Inches(0.3), caption, size=12, bold=True, color=MUTED)
        y += Inches(0.35)
    h = h or console_height(lines, size)
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    shp.fill.solid()
    shp.fill.fore_color.rgb = BAND
    shp.line.color.rgb = LINE
    shp.line.width = Pt(0.75)
    shp.shadow.inherit = False
    tf = shp.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = Inches(0.18)
    tf.margin_top = tf.margin_bottom = Inches(0.14)
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line if line else " "
        p.alignment = PP_ALIGN.LEFT
        p.line_spacing = 1.1
        bold = line.startswith("$")
        style_runs(p, size, bold=bold, color=ACCENT if bold else TEXT, font=MONO)
    return shp


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def frame(slide, title, number):
    add_text(slide, MARGIN, Inches(0.45), CONTENT_W, Inches(0.7), title, size=28, bold=True)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, MARGIN, Inches(1.15), Inches(0.9), Emu(38100))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()
    add_text(
        slide, MARGIN, SLIDE_H - Inches(0.5), Inches(6), Inches(0.3), f"CSS4005 \u00b7 {PREFIX}", size=10, color=MUTED
    )
    add_text(
        slide,
        SLIDE_W - MARGIN - Inches(1),
        SLIDE_H - Inches(0.5),
        Inches(1),
        Inches(0.3),
        str(number),
        size=10,
        color=MUTED,
        align=PP_ALIGN.RIGHT,
    )


def add_image(slide, name, x, y, max_w, max_h):
    path = EV / name
    with Image.open(path) as im:
        iw, ih = im.size
    scale = min(max_w / iw, max_h / ih)
    w, h = int(iw * scale), int(ih * scale)
    pic = slide.shapes.add_picture(str(path), x + (max_w - w) // 2, y, w, h)
    pic.line.color.rgb = LINE
    pic.line.width = Pt(0.75)
    return pic


def add_table(slide, x, y, w, rows, col_widths, size=16, row_h=Inches(0.58)):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), x, y, w, row_h * len(rows))
    tbl_pr = shape._element.graphic.graphicData.tbl.tblPr
    style_id = tbl_pr.find(qn("a:tableStyleId"))
    if style_id is None:
        style_id = tbl_pr.makeelement(qn("a:tableStyleId"), {})
        tbl_pr.append(style_id)
    style_id.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # No Style, Table Grid
    table = shape.table
    for i, cw in enumerate(col_widths):
        table.columns[i].width = cw
    for r, row in enumerate(rows):
        table.rows[r].height = row_h
        for c, val in enumerate(row):
            cell = table.cell(r, c)
            cell.text = val
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = BAND if r == 0 else WHITE
            for p in cell.text_frame.paragraphs:
                style_runs(p, size, bold=(r == 0))
    return table


def node(slide, x, y, w, h, text, size=13, bold=False):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    shp.adjustments[0] = 0.12
    shp.fill.solid()
    shp.fill.fore_color.rgb = WHITE
    shp.line.color.rgb = ACCENT
    shp.line.width = Pt(1)
    shp.shadow.inherit = False
    tf = shp.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.alignment = PP_ALIGN.CENTER
        style_runs(p, size if i == 0 else size - 2, bold=(bold and i == 0), color=TEXT if i == 0 else MUTED)
    return shp


def zone(slide, x, y, w, h, label):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    shp.fill.solid()
    shp.fill.fore_color.rgb = BAND
    shp.line.color.rgb = LINE
    shp.line.width = Pt(0.75)
    shp.shadow.inherit = False
    add_text(slide, x + Inches(0.1), y + Inches(0.04), w - Inches(0.2), Inches(0.3), label, size=11, color=MUTED)


def arrow(slide, x1, y1, x2, y2):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    conn.line.color.rgb = ACCENT
    conn.line.width = Pt(1.25)
    ln = conn.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))


def build():
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank = prs.slide_layouts[6]
    counter = [0]

    def new_slide(title=None):
        counter[0] += 1
        s = prs.slides.add_slide(blank)
        if title:
            frame(s, title, counter[0])
        return s

    left_w = Inches(5.3)
    right_x = MARGIN + left_w + Inches(0.4)
    right_w = SLIDE_W - MARGIN - right_x

    # 1. Title
    s = new_slide()
    add_text(s, MARGIN, Inches(2.2), Inches(11), Inches(1), "Library Books Platform on AWS", size=40, bold=True)
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, MARGIN, Inches(3.25), Inches(1.2), Emu(50800))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()
    add_text(
        s,
        MARGIN,
        Inches(3.5),
        Inches(11),
        Inches(0.6),
        "CSS4005 Final Project \u2014 self-hosted MySQL, ClickHouse and k3s",
        size=22,
        color=MUTED,
    )
    add_text(
        s,
        MARGIN,
        Inches(5.3),
        Inches(11),
        Inches(1.0),
        ["Anton Belov (0564)", "github.com/lolylon/css4005-ci-anton-belov-0564"],
        size=16,
    )
    set_notes(
        s,
        "Здравствуйте. Я Антон Белов, вариант 0564. Тема — платформа библиотеки книг на AWS: "
        "Kubernetes на k3s, свой MySQL с репликой и ClickHouse. Всё поднимается через Terraform.",
    )

    # 2. Variant
    s = new_slide("My variant")
    add_table(
        s,
        MARGIN,
        TOP,
        CONTENT_W,
        [
            ["Parameter", "Value", "Parameter", "Value"],
            ["Theme", "Library books", "Cluster", "k3s on autoscaled VMs"],
            ["Prefix", PREFIX, "HPA CPU target", "60%"],
            ["VPC CIDR", "10.195.0.0/16", "Password policy", "\u226514 chars + symbol"],
            ["Traffic", "spiky", "Alarms", "CPU 80%, 5xx 20/min"],
            ["RPO / RTO", "15 min / 30 min", "Backup retention", "30 days"],
            ["Database", "MySQL + ClickHouse", "Budget", "$15 / month"],
        ],
        [Inches(2.2), Inches(3.85), Inches(2.3), Inches(3.78)],
        row_h=Inches(0.62),
    )
    set_notes(
        s,
        "Это параметры моего варианта. Каждый применён в коде: CIDR в модуле network, "
        "HPA 60% в deploy/k8s/hpa.yaml, политика паролей в MySQL и в приложении, "
        "пороги алармов в модуле monitoring, бюджет $15 в модуле budget.",
    )

    # 3. Architecture
    s = new_slide("Architecture")
    vx, vy, vw, vh = MARGIN, Inches(2.05), Inches(9.0), Inches(4.75)
    vpc = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, vx, vy, vw, vh)
    vpc.fill.background()
    vpc.line.color.rgb = ACCENT
    vpc.line.width = Pt(1)
    vpc.line.dash_style = 4
    vpc.shadow.inherit = False
    add_text(
        s,
        vx,
        vy - Inches(0.34),
        Inches(4.5),
        Inches(0.3),
        "VPC 10.195.0.0/16 \u00b7 2 zones",
        size=12,
        bold=True,
        color=ACCENT,
    )

    bx, bw, bh = vx + Inches(0.2), vw - Inches(0.4), Inches(1.3)
    zone(s, bx, vy + Inches(0.18), bw, bh, "Public subnets  10.195.0.0/24, 10.195.1.0/24")
    zone(s, bx, vy + Inches(1.68), bw, bh, "App subnets  10.195.10.0/24, 10.195.11.0/24")
    zone(s, bx, vy + Inches(3.18), bw, bh, "DB subnets  10.195.20.0/24, 10.195.21.0/24  \u00b7  SG + NACL")

    nw, nh = Inches(2.4), Inches(0.78)
    c1, c2, c3 = bx + Inches(0.35), bx + Inches(3.0), bx + Inches(5.85)
    r1, r2, r3 = vy + Inches(0.52), vy + Inches(2.02), vy + Inches(3.52)
    inet = node(s, c2, Inches(1.4), nw, Inches(0.42), "Internet", size=12)
    alb = node(s, c2, r1, nw, nh, "ALB\nHTTPS 443, health /readyz", bold=True)
    node(s, c3, r1, nw, nh, "NAT instance\nt3.micro, outbound only")
    node(s, c1, r2, nw, nh, "k3s server\ncontrol plane")
    agt = node(s, c2, r2, nw, nh, "k3s agents (ASG)\napp pods, HPA 60%")
    node(s, c3, r2, nw, nh, "Traefik ingress\nNodePort 30080")
    mp = node(s, c1, r3, nw, nh, "MySQL primary\nus-east-1a")
    mr = node(s, c2, r3, nw, nh, "MySQL replica\nus-east-1b, GTID")
    ch = node(s, c3, r3, nw, nh, "ClickHouse\nanalytics events")

    mid = nw // 2
    arrow(s, c2 + mid, inet.top + inet.height, c2 + mid, alb.top)
    arrow(s, c2 + mid, alb.top + nh, c2 + mid, agt.top)
    arrow(s, c2 + mid - Inches(0.5), agt.top + nh, c1 + mid + Inches(0.4), mp.top)
    arrow(s, c2 + mid + Inches(0.5), agt.top + nh, c3 + mid - Inches(0.4), ch.top)
    arrow(s, c1 + nw, mp.top + nh // 2, mr.left, mr.top + nh // 2)

    sx, sw = Inches(10.0), Inches(2.73)
    add_text(s, sx, Inches(1.71), sw, Inches(0.3), "AWS services", size=12, bold=True, color=ACCENT)
    for i, label in enumerate(
        [
            "S3\nfiles + mysqldump backups",
            "Secrets Manager\nDB passwords, k3s token",
            "ECR\napp image, tag = git SHA",
            "CloudWatch + SNS\n4 alarms, email",
            "AWS Budgets\n$15 limit",
        ]
    ):
        node(s, sx, vy + i * Inches(0.97), sw, Inches(0.78), label)
    set_notes(
        s,
        "Три слоя подсетей в двух зонах. Снаружи открыт только ALB. ALB ведёт на Traefik через "
        "NodePort 30080, health check — /readyz. База только в DB-подсетях: SG пускает 3306 только от k3s, "
        "плюс NACL вторым слоем. Реплика MySQL в другой зоне, асинхронная GTID-репликация. "
        "Приватные подсети выходят в интернет через NAT-инстанс.",
    )

    # 4. Network and security
    s = new_slide("Network and security")
    add_bullets(
        s,
        MARGIN,
        TOP,
        left_w,
        Inches(5),
        [
            "Only the ALB is open to the internet (80, 443)",
            "Security groups chained by reference, not by CIDR",
            "NACL on DB subnets as a second layer",
            "No public SSH, access through SSM",
            "Passwords live in Secrets Manager, not in git",
        ],
    )
    add_table(
        s,
        right_x,
        TOP,
        right_w,
        [
            ["Security group", "Inbound", "From"],
            ["sg-alb", "80, 443", "0.0.0.0/0"],
            ["sg-k3s", "30080", "sg-alb"],
            ["sg-k3s", "all", "itself (cluster)"],
            ["sg-db", "3306, 8123, 9000", "sg-k3s"],
            ["sg-db", "3306", "itself (replication)"],
        ],
        [Inches(1.9), Inches(2.3), Inches(2.33)],
        size=15,
        row_h=Inches(0.5),
    )
    console(
        s,
        right_x,
        Inches(4.9),
        right_w,
        [
            "$ nc -vz 34.231.218.250 3306   # from the internet",
            "result=TIMEOUT/FILTERED",
            "mysql_private=10.195.20.129 (not reachable from Internet)",
        ],
        size=12,
    )
    set_notes(
        s,
        "SG связаны ссылками друг на друга: k3s принимает трафик только от SG балансировщика, "
        "база — только от SG k3s. Проверка снаружи: порт 3306 не отвечает, timeout.",
    )

    # 5. Kubernetes
    s = new_slide("Kubernetes on k3s")
    add_bullets(
        s,
        MARGIN,
        TOP,
        left_w,
        Inches(5),
        [
            "1 server and worker nodes in an Auto Scaling Group",
            "Nodes in both zones",
            "Deployment with probes /healthz and /readyz",
            "HPA on CPU 60%, from 2 to 8 pods",
            "Container runs as non-root",
        ],
    )
    console(
        s,
        right_x,
        TOP,
        right_w,
        [
            "$ kubectl get nodes",
            "NAME              STATUS  ROLES",
            "ip-10-195-10-158  Ready   <none>",
            "ip-10-195-10-160  Ready   control-plane",
            "ip-10-195-11-224  Ready   <none>",
            "",
            "$ kubectl -n campus-app get hpa",
            "NAME        TARGETS      MIN  MAX  REPLICAS",
            "campus-app  cpu: 3%/60%  2    8    4",
            "",
            "$ curl -k https://<alb>/readyz",
            '{"ready":true,"checks":{"db":true,"storage":true}}',
        ],
        size=13,
    )
    set_notes(
        s,
        "Три ноды в статусе Ready, одна из них control-plane. HPA настроен на 60% CPU, "
        "во время нагрузки поднял поды с 2 до 4. readyz проверяет и базу, и S3.",
    )

    # 6. Database
    s = new_slide("Self-hosted database")
    add_bullets(
        s,
        MARGIN,
        TOP,
        left_w,
        Inches(5),
        [
            "MySQL 8 primary in 1a, replica in 1b",
            "Roles: admin, app_rw, app_ro, repl",
            "mysqldump to S3 every 15 minutes (RPO)",
            "EBS snapshots, kept 30 days",
            "ClickHouse stores analytics events",
        ],
    )
    backups = console(
        s,
        right_x,
        TOP,
        right_w,
        [
            f"$ aws s3 ls s3://{PREFIX}-files/backups/mysql/",
            "2026-11-13 15:00:03  483  20261113T100001Z.sql.gz",
            "2026-11-13 15:15:03  793  20261113T101501Z.sql.gz",
            "2026-11-13 15:30:03  794  20261113T103001Z.sql.gz",
        ],
        size=13,
    )
    console(
        s,
        right_x,
        backups.top + backups.height + Inches(0.3),
        right_w,
        [
            "$ mysql -e 'SHOW REPLICA STATUS\\G'",
            "Replica_IO_Running: Yes",
            "Replica_SQL_Running: Yes",
            "Seconds_Behind_Source: 0",
            "Source_Host: 10.195.20.129",
        ],
        size=13,
    )
    set_notes(
        s,
        "Бэкапы идут каждые 15 минут: 15:00, 15:15, 15:30 — это RPO. Реплика работает без отставания. "
        "RDS не использовал: задание требует self-hosted, и RDS не вписывается в $15.",
    )

    # 7. Drills summary
    s = new_slide("Failure drills")
    add_table(
        s,
        MARGIN,
        TOP,
        CONTENT_W,
        [
            ["Drill", "What I did", "Result"],
            ["Pod self-healing", "Deleted both app pods", "Ready again after 30 s"],
            ["Node drain", "Drained one worker node", "Pods moved, /readyz 200"],
            ["Zone failure", "Took out us-east-1a workers", "Service kept answering"],
            ["Autoscaling", "Generated load", "HPA scaled 2 \u2192 4 pods"],
            ["Restore", "Restored the latest dump from S3", "2 s, limit is 30 min"],
            ["Alarm", "CPU load on a node", "ALARM, then OK, email sent"],
        ],
        [Inches(2.6), Inches(5.0), Inches(4.53)],
        row_h=Inches(0.6),
    )
    add_text(
        s,
        MARGIN,
        Inches(6.0),
        CONTENT_W,
        Inches(0.5),
        "Deleting both pods at once gave a 30 s gap (502). Draining one node gave no gap.",
        size=14,
        color=MUTED,
    )
    set_notes(
        s,
        "Важное наблюдение: когда я удалил оба пода сразу, было около 30 секунд без ответа, ALB отдавал 502 — "
        "живых подов не осталось. При drain одной ноды разрыва не было, второй под продолжал отвечать.",
    )

    # 8. Self-healing evidence
    s = new_slide("Self-healing and node drain")
    half = (CONTENT_W - Inches(0.4)) // 2
    console(
        s,
        MARGIN,
        TOP,
        half,
        [
            "$ kubectl delete pod --all -n campus-app",
            "readyz_before=200",
            "t=10s ready_pods=0 readyz=502",
            "t=20s ready_pods=0 readyz=404",
            "t=30s ready_pods=2 readyz=200",
            "SELFHEAL_OK after 30s",
            "",
            "$ curl -X POST /api/items",
            'create 201 "Drill book"',
        ],
        size=14,
        caption="Both pods deleted",
    )
    console(
        s,
        MARGIN + half + Inches(0.4),
        TOP,
        half,
        [
            "$ kubectl drain ip-10-195-10-158",
            "node/ip-10-195-10-158 cordoned",
            "evicting pod campus-app-...-tvmcj",
            "node/ip-10-195-10-158 drained",
            "",
            "$ kubectl get pods -o wide",
            "4 pods Running on 10-160, 11-224",
            "readyz=200",
            "node/ip-10-195-10-158 uncordoned",
        ],
        size=14,
        caption="One node drained",
    )
    set_notes(
        s,
        "Слева — ReplicaSet пересоздал поды за 30 секунд, после этого приложение снова принимает запись. "
        "Справа — drain ноды: под вытеснен и запущен на других нодах, readyz всё время 200.",
    )

    # 9. Password policy
    s = new_slide("Password policy")
    add_bullets(
        s,
        MARGIN,
        TOP,
        left_w,
        Inches(5),
        [
            "Minimum 14 characters, a symbol is required",
            "Checked in MySQL with validate_password",
            "Same rule in the app API and in a CI test",
            "app_ro cannot write, app_rw cannot create users",
        ],
    )
    console(
        s,
        right_x,
        TOP,
        right_w,
        [
            "$ POST /api/admin/check-password",
            '"short"            -> {"ok":false, "min_length":false}',
            '"Password1"        -> {"ok":false, "has_symbol":false}',
            '"GoodPassw0rd!xY"  -> {"ok":true}',
            "",
            "$ mysql> CREATE USER ... BY 'short';",
            "ERROR 1819 (HY000): Your password does not",
            "satisfy the current policy requirements",
            "",
            "$ mysql> CREATE USER ... BY 'GoodPassw0rd!xY';",
            "Query OK (user dropped after the test)",
        ],
        size=13,
    )
    set_notes(
        s,
        "Политика проверяется в трёх местах: в MySQL, в эндпоинте приложения и в CI. "
        "Короткий пароль и пароль без символа отклоняются, MySQL возвращает ошибку 1819.",
    )

    # 10. Monitoring
    s = new_slide("Monitoring and alerts")
    add_bullets(
        s,
        MARGIN,
        TOP,
        left_w,
        Inches(5),
        [
            "cpu-high: CPU above 80%",
            "5xx-high: more than 20 errors per minute",
            "unhealthy-targets and mysql-status",
            "Every alarm emails me through SNS",
            "JSON logs with request_id",
        ],
    )
    alarms = console(
        s,
        right_x,
        TOP,
        right_w,
        [
            "$ aws cloudwatch describe-alarms   # during load",
            f"{PREFIX}-cpu-high      ALARM",
            "",
            "$ aws cloudwatch describe-alarms   # after load",
            f"{PREFIX}-cpu-high      OK",
        ],
        size=13,
    )
    add_image(s, f"{PREFIX}-sns-confirmed.png", right_x, alarms.top + alarms.height + Inches(0.3), right_w, Inches(2.6))
    set_notes(
        s,
        "Четыре аларма, два порога из варианта. Нагрузил CPU — cpu-high ушёл в ALARM, "
        "после снятия нагрузки вернулся в OK. Подписка на почту подтверждена.",
    )

    # 11. Cost
    s = new_slide("Cost: staying under $15")
    add_table(
        s,
        MARGIN,
        TOP,
        CONTENT_W,
        [
            ["Decision", "Why"],
            ["NAT instance instead of NAT Gateway", "NAT Gateway alone costs about $32 per month"],
            ["t3.micro and t3.small instances", "Smallest sizes that still run the stack"],
            ["S3 lifecycle: IA, expire after 30 days", "Old backups do not pile up"],
            ["Deploy, test, then destroy", "Paid only for the hours of testing"],
        ],
        [Inches(5.3), Inches(6.83)],
        row_h=Inches(0.62),
    )
    add_text(
        s,
        MARGIN,
        Inches(5.0),
        CONTENT_W,
        Inches(1.0),
        [
            "Trade-off: one NAT instance is a single point of failure for outbound traffic.",
            "Accepted for the lab and recorded in ADR-001.",
        ],
        size=15,
        color=MUTED,
    )
    set_notes(
        s,
        "Главное решение по деньгам — NAT-инстанс вместо NAT Gateway. Минус: единая точка отказа "
        "для исходящего трафика, это записано в ADR-001.",
    )

    # 12. Problems
    s = new_slide("Problems I ran into")
    add_table(
        s,
        MARGIN,
        TOP,
        CONTENT_W,
        [
            ["Problem", "Fix"],
            ["t3.nano not allowed on the free plan", "NAT moved to t3.micro"],
            ["Private subnets had no internet", "Fixed NAT user-data and iptables MASQUERADE"],
            ["MySQL listened only on 127.0.0.1", "bind-address 0.0.0.0, access limited by SG"],
            ["Pods could not reach S3", "IMDS hop limit raised from 1 to 2"],
            ["Ingress returned 404", "Added the Traefik IngressClass"],
            ["Replica could not log in to primary", "Fixed repl user auth and GTID settings"],
        ],
        [Inches(5.6), Inches(6.53)],
        row_h=Inches(0.6),
    )
    set_notes(
        s,
        "Это реальные проблемы при развёртывании. Самая неочевидная — IMDS hop limit: из контейнера "
        "до метаданных на один сетевой хоп больше, и при лимите 1 поды не получали IAM-креды.",
    )

    # 13. IaC and teardown
    s = new_slide("Infrastructure as code and teardown")
    add_bullets(
        s,
        MARGIN,
        TOP,
        left_w,
        Inches(5),
        [
            "9 Terraform modules, from network to budget",
            "Remote state in S3 with a DynamoDB lock",
            "Bootstrap scripts set up every VM on boot",
            "After the drills: terraform destroy",
            "Nothing billable left under the project tag",
        ],
    )
    console(
        s,
        right_x,
        TOP,
        right_w,
        [
            "$ terraform state list",
            "(empty)",
            "",
            "$ aws ec2 describe-instances --filters Project=...",
            "(empty, no running instances)",
            "",
            "$ aws elbv2 describe-load-balancers",
            "(empty, no ALB)",
            "",
            "$ aws ec2 describe-vpcs --filters Project=...",
            "(empty, no VPC)",
        ],
        size=13,
    )
    set_notes(
        s,
        "Вся инфраструктура в Terraform, состояние в S3 с блокировкой в DynamoDB. "
        "После дриллов сделал destroy и проверил, что по тегу проекта ничего не осталось.",
    )

    # 14. Summary
    s = new_slide("Summary")
    add_bullets(
        s,
        MARGIN,
        TOP,
        Inches(10),
        Inches(3.2),
        [
            "All variant parameters are applied in code",
            "Drills passed: self-healing, drain, zone, HPA, restore, alarms, failover",
            "Failover promote timed at 122 s; restore 2 s — both under 30 min RTO",
            "Backups every 15 min (RPO); stack destroyed after testing for budget",
        ],
        size=20,
    )
    add_text(
        s,
        MARGIN,
        Inches(4.6),
        Inches(11),
        Inches(0.9),
        ["Next: a second k3s server, automatic MySQL failover,", "Prometheus scraping /metrics inside the cluster."],
        size=16,
        color=MUTED,
    )
    add_text(s, MARGIN, Inches(6.0), Inches(10), Inches(0.5), "Thank you. Questions?", size=22, bold=True)
    set_notes(
        s,
        "Итог: вариант применён полностью, дриллы пройдены, стек удалён. "
        "Что бы улучшил: второй сервер k3s, автоматический failover MySQL и Prometheus.",
    )

    prs.save(OUT)
    print(f"Wrote {OUT} ({counter[0]} slides)")


if __name__ == "__main__":
    build()
