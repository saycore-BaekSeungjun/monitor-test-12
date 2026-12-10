#!/usr/bin/env python3
import re
import subprocess
import sys
import time

APP_NAME = "agent_app.py"
APP_PORT = 15034
LOG_PATH = "/var/log/agent-app/monitor.log"
LIMITS = {"CPU": 20.0, "MEM": 10.0, "DISK": 80.0}

RE_CPU = re.compile(r"(\d+(?:\.\d+)?)\s*id")
RE_MEM = re.compile(r"Mem:\s+(\d+)\s+(\d+)")
RE_DISK = re.compile(r"(\d+)%\s+/$", re.M)


def run_cmd(command):
    proc = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, _ = proc.communicate()
    return out.decode("utf-8", "replace")


def get_process():
    for line in run_cmd("ps aux").splitlines():
        if APP_NAME in line and "grep" not in line:
            parts = line.split(None, 10)
            return {"pid": parts[1], "cpu": float(parts[2]), "mem": float(parts[3])}
    return None


def check_port():
    output = run_cmd("netstat -tln 2>/dev/null || ss -tln")
    return re.search(rf"[:.]{APP_PORT}\s", output) is not None


def get_cpu():
    m = RE_CPU.search(run_cmd("top -bn1 | head -5"))
    return round(100 - float(m.group(1)), 1) if m else -1.0


def get_mem():
    m = RE_MEM.search(run_cmd("free -k"))
    if not m:
        return -1.0
    total, used = map(int, m.groups())
    return round(used / total * 100, 1)


def get_disk():
    m = RE_DISK.search(run_cmd("df -h"))
    return float(m.group(1)) if m else -1.0


def make_report(proc_info, port_ok, cpu, mem, disk):
    rows = ["====== SYSTEM MONITOR RESULT ======", "", "[HEALTH CHECK]"]
    if proc_info:
        rows.append(f"Checking process '{APP_NAME}'... [OK] (PID: {proc_info['pid']})")
    else:
        rows.append(f"Checking process '{APP_NAME}'... [FAIL]")
    rows.append(f"Checking port {APP_PORT}... " + ("[OK]" if port_ok else "[FAIL]"))
    rows += ["", "[RESOURCE MONITORING]", f"CPU Usage : {cpu}%", f"MEM Usage : {mem}%", f"DISK Used : {disk}%", ""]
    for key, value in (("CPU", cpu), ("MEM", mem), ("DISK", disk)):
        if value > LIMITS[key]:
            rows.append(f"[WARNING] {key} threshold exceeded ({value}% > {LIMITS[key]}%)")
    return "\n".join(rows)


def write_log(proc_info, cpu, mem, disk):
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    pid = proc_info["pid"] if proc_info else "-"
    log_line = "[%s] PID:%s CPU:%.1f%% MEM:%.1f%% DISK_USED:%d%%\n" % (now, pid, cpu, mem, disk)
    try:
        with open(LOG_PATH, "a") as fp:
            fp.write(log_line)
    except PermissionError:
        sys.stderr.write("cannot write %s\n" % LOG_PATH)
        return False
    return True


if __name__ == "__main__":
    proc_info = get_process()
    port_ok = check_port()
    cpu, mem, disk = get_cpu(), get_mem(), get_disk()
    print(make_report(proc_info, port_ok, cpu, mem, disk))
    if write_log(proc_info, cpu, mem, disk):
        print(f"\n[INFO] Log appended: {LOG_PATH}")
    sys.exit(0 if proc_info and port_ok else 1)
