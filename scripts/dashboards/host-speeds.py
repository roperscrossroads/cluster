#!/usr/bin/env python3
"""Generate the "Host disk and network speeds" GrafanaDashboard manifest.

Usage (from the repo root):
    python3 scripts/dashboards/host-speeds.py

Writes kubernetes/apps/observability/grafana/app/grafanadashboard-host-speeds.yaml.
Reads node_exporter from job="proxmox-hosts" and job="bare-metal-hosts". The manifest goes through Flux post-build
substitution, so the output must not contain a dollar followed by a brace.
"""
import json, pathlib
DS = {"type": "prometheus", "uid": "$datasource"}
JOB = 'job=~"proxmox-hosts|bare-metal-hosts", host=~"$host"'
# whole disks only: no partitions, LVM, zvols, loops, optical
DISK = 'device=~"nvme[0-9]+n[0-9]+|sd[a-z]+|vd[a-z]+|mmcblk[0-9]+"'
# physical NICs only: bridges, taps, veths and the like would count traffic twice
NIC = 'device!~"lo|veth.*|tap.*|fw.*|vmbr.*|bond.*|docker.*|br-.*|cali.*|cilium.*|lxc.*|flannel.*|wg.*|tailscale.*|virbr.*"'
panels = []; y = [0]
def ts(title, expr, legend, x, w, desc, unit, h=9, stack=False):
    panels.append({"type": "timeseries", "title": title, "description": desc, "datasource": DS,
        "gridPos": {"h": h, "w": w, "x": x, "y": y[0]},
        "targets": [{"datasource": DS, "refId": "A", "expr": expr, "legendFormat": legend}],
        "options": {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["lastNotNull", "max"]}, "tooltip": {"mode": "multi", "sort": "desc"}},
        "fieldConfig": {"defaults": {"unit": unit, "custom": {"drawStyle": "line", "lineWidth": 1, "fillOpacity": 10, "showPoints": "never", "spanNulls": False,
            "stacking": {"mode": "normal" if stack else "none"}}}, "overrides": []}})
def bars(title, expr, legend, x, w, desc, unit):
    panels.append({"type": "bargauge", "title": title, "description": desc, "datasource": DS,
        "gridPos": {"h": 8, "w": w, "x": x, "y": y[0]},
        "targets": [{"datasource": DS, "refId": "A", "expr": expr, "legendFormat": legend, "instant": True}],
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "values": False}, "orientation": "horizontal", "displayMode": "gradient", "showUnfilled": True},
        "fieldConfig": {"defaults": {"unit": unit, "min": 0, "color": {"mode": "continuous-GrYlRd"}}, "overrides": []}})
def row(title):
    panels.append({"type": "row", "title": title, "collapsed": False, "gridPos": {"h": 1, "w": 24, "x": 0, "y": y[0]}, "panels": []}); y[0] += 1

row("Right now (1 minute average)")
bars("Disk read, per host", f'sum by (host) (rate(node_disk_read_bytes_total{{{JOB}, {DISK}}}[1m]))', "{{host}}", 0, 6, "All whole disks of a host added up.", "Bps");
bars("Disk write, per host", f'sum by (host) (rate(node_disk_written_bytes_total{{{JOB}, {DISK}}}[1m]))', "{{host}}", 6, 6, "All whole disks of a host added up.", "Bps")
bars("Network in, per host", f'sum by (host) (rate(node_network_receive_bytes_total{{{JOB}, {NIC}}}[1m]))', "{{host}}", 12, 6, "Physical NICs only (bridges and virtual NICs are left out so traffic is not counted twice).", "Bps")
bars("Network out, per host", f'sum by (host) (rate(node_network_transmit_bytes_total{{{JOB}, {NIC}}}[1m]))', "{{host}}", 18, 6, "Physical NICs only.", "Bps")
y[0] += 8
row("Disks")
ts("Disk read", f'rate(node_disk_read_bytes_total{{{JOB}, {DISK}}}[$__rate_interval])', "{{host}} {{device}}", 0, 12,
   "Per whole disk. A disk near 100 percent busy (right) is the limit even when its MB/s looks low: small reads from many readers.", "Bps")
ts("Disk write", f'rate(node_disk_written_bytes_total{{{JOB}, {DISK}}}[$__rate_interval])', "{{host}} {{device}}", 12, 12, "Per whole disk.", "Bps")
y[0] += 9
ts("Disk busy", f'rate(node_disk_io_time_seconds_total{{{JOB}, {DISK}}}[$__rate_interval])', "{{host}} {{device}}", 0, 12,
   "Share of time the disk had a request in flight. Near 1 means saturated.", "percentunit")
ts("Disk read latency", f'rate(node_disk_read_time_seconds_total{{{JOB}, {DISK}}}[$__rate_interval]) / rate(node_disk_reads_completed_total{{{JOB}, {DISK}}}[$__rate_interval])', "{{host}} {{device}}", 12, 12,
   "Average time per read request.", "s")
y[0] += 9
row("Network")
ts("Network in", f'rate(node_network_receive_bytes_total{{{JOB}, {NIC}}}[$__rate_interval])', "{{host}} {{device}}", 0, 12,
   "Per physical NIC. 2.5 Gb/s is about 290 MB/s; 1 Gb/s is about 118 MB/s.", "Bps")
ts("Network out", f'rate(node_network_transmit_bytes_total{{{JOB}, {NIC}}}[$__rate_interval])', "{{host}} {{device}}", 12, 12, "Per physical NIC.", "Bps")
y[0] += 9
ts("Network errors and drops", f'sum by (host, device) (rate(node_network_receive_errs_total{{{JOB}, {NIC}}}[$__rate_interval]) + rate(node_network_transmit_errs_total{{{JOB}, {NIC}}}[$__rate_interval]) + rate(node_network_receive_drop_total{{{JOB}, {NIC}}}[$__rate_interval]) + rate(node_network_transmit_drop_total{{{JOB}, {NIC}}}[$__rate_interval]))',
   "{{host}} {{device}}", 0, 12, "Should be flat at zero.", "pps", h=7)
ts("Host up", f'up{{job=~"proxmox-hosts|bare-metal-hosts", host=~"$host"}}', "{{host}}", 12, 12, "1 = scraped. 0 usually means the firewall rule from the k8s VLAN is missing.", "none", h=7)
y[0] += 7
dash = {"uid": "host-speeds", "title": "Host disk and network speeds", "tags": ["node-exporter", "hosts", "storage"], "editable": True, "schemaVersion": 39,
        "time": {"from": "now-3h", "to": "now"}, "refresh": "30s", "panels": panels,
        "templating": {"list": [
          {"name": "datasource", "type": "datasource", "query": "prometheus", "current": {"text": "prometheus", "value": "prometheus"}, "hide": 0, "label": "Data source"},
          {"name": "host", "type": "query", "datasource": DS,
           "query": {"query": 'label_values(node_uname_info{job=~"proxmox-hosts|bare-metal-hosts"}, host)', "refId": "host"},
           "definition": 'label_values(node_uname_info{job=~"proxmox-hosts|bare-metal-hosts"}, host)', "refresh": 2, "multi": True, "includeAll": True, "allValue": ".*",
           "current": {"text": "All", "value": "$__all"}, "label": "Host"}]}}
out = json.dumps(dash, indent=2)
if "$" + "{" in out:
    raise SystemExit("dollar-brace in the JSON: Flux substitution would eat it")
HEADER = ('---\n# Host disk and network speeds: disk read, write, busy and latency per whole disk, and\n'
 '# network in, out and errors per physical NIC, for every host with a node_exporter\n'
 '# (the mini hosts and the other bare-metal hosts). Built for watching\n'
 '# large copies during the data consolidation.\n#\n'
 '# Generated by scripts/dashboards/host-speeds.py; edit that and rerun it\n'
 '# (python3 scripts/dashboards/host-speeds.py) rather than hand-editing the JSON.\n#\n'
 '# This file goes through Flux post-build substitution, so the JSON must not\n'
 '# contain a dollar followed by a brace: Grafana variables are written $host,\n'
 '# $__rate_interval, never with braces.\n'
 'apiVersion: grafana.integreatly.org/v1beta1\nkind: GrafanaDashboard\nmetadata:\n  name: host-speeds\nspec:\n  instanceSelector:\n    matchLabels:\n      dashboards: grafana\n  folder: hosts\n  json: |\n')
dest = pathlib.Path(__file__).resolve().parents[2] / "kubernetes/apps/observability/grafana/app/grafanadashboard-host-speeds.yaml"
dest.write_text(HEADER + "".join("    " + line if line.strip() else line for line in (out + "\n").splitlines(True)))
print(f"wrote {dest}")
