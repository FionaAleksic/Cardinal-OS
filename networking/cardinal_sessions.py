"""Bounded IPv4 connection tracking snapshot for confirmed data segments."""
import ipaddress as ip
import os
import selectors
import subprocess
import time

ACTION = "sessions-list"
COMMAND = ("/usr/sbin/conntrack", "-L", "-f", "ipv4", "-o", "extended")
MAX_CAPTURE = 128 * 1024
MAX_REPLY = 32 * 1024
MAX_ROWS = 64
MAX_LINKS = 128
MAX_SCOPE = 32
COMMAND_TIMEOUT = 0.4
CACHE_SECONDS = 3
SCOPE = "confirmed-lan-dmz"
TCP_STATES = frozenset(("NONE", "SYN_SENT", "SYN_RECV", "SYN_SENT2", "ESTABLISHED",
                        "FIN_WAIT", "CLOSE_WAIT", "LAST_ACK", "TIME_WAIT", "CLOSE", "LISTEN"))
UDP_STATES = frozenset(("UNREPLIED", "ASSURED", "TRACKED"))


def dump():
    """Only dump; never supply command flags or arguments from the request."""
    deadline = time.monotonic() + COMMAND_TIMEOUT
    output = bytearray()
    with subprocess.Popen(COMMAND, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env={"LC_ALL": "C"}) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError("Connection tracking is unavailable")
                    chunk = os.read(proc.stdout.fileno(), min(8192, MAX_CAPTURE + 1 - len(output)))
                    if not chunk:
                        if proc.wait(timeout=max(0, deadline - time.monotonic())) != 0:
                            raise ValueError("Connection tracking is unavailable")
                        return bytes(output), False
                    output.extend(chunk)
                    if len(output) > MAX_CAPTURE:
                        # Keep only complete lines from the capped prefix.
                        return bytes(output[:MAX_CAPTURE]).rpartition(b"\n")[0], True
        finally:
            if proc.poll() is None:
                proc.kill()


def scope_for(interfaces, inventory):
    """Match only saved, confirmed, present, non-management LAN and DMZ interfaces."""
    if len(interfaces) > MAX_LINKS or len(inventory) > MAX_LINKS:
        raise ValueError("Too many interface records")
    all_addresses = set()
    protected = set()
    by_name = {}
    for item in inventory:
        if len(item["addresses"]) > MAX_LINKS:
            raise ValueError("Too many addresses on an interface")
        records = {ip.IPv4Interface(a) for a in item["addresses"] if ":" not in a}
        all_addresses.update(a.ip for a in records)
        if item["protected"]:
            protected.update(a.network for a in records)
        by_name[item["name"]] = (item, records)
    if not protected or len(protected) > MAX_SCOPE:
        raise ValueError("Management address scope unavailable")
    inside = set()
    for name, cfg in interfaces.items():
        found = by_name.get(name)
        if not found or cfg["role"] not in ("LAN", "DMZ"):
            continue
        item, records = found
        addr = ip.IPv4Interface(cfg["address"])
        if (item["protected"] or not item["up"] or item["mac"] != cfg["mac"]
                or records != {addr} or any(addr.network.overlaps(n) for n in protected)):
            continue
        inside.add(addr.network)
    if len(inside) > MAX_SCOPE:
        raise ValueError("Too many monitored segments")
    return frozenset(inside), frozenset(all_addresses), frozenset(protected)


def monitorable(addr):
    return not (addr.is_unspecified or addr.is_loopback or addr.is_multicast or addr.is_link_local or addr.is_reserved)


def address(text):
    addr = ip.IPv4Address(text)
    if not monitorable(addr):
        raise ValueError("Not a monitored IPv4 address")
    return addr


def decimal(value, limit):
    if not value.isascii() or not value.isdecimal() or len(value) > len(str(limit)):
        raise ValueError("Invalid number")
    number = int(value)
    if number > limit:
        raise ValueError("Number out of range")
    return number


def parse_row(line, scope):
    if len(line) > 1024:
        raise ValueError("Unexpected connection tracking record length")
    parts = line.decode("ascii").split()
    if not parts or parts[:2] == ["ipv6", "10"]:
        return None
    if len(parts) < 5 or parts[:2] != ["ipv4", "2"]:
        raise ValueError("Unexpected connection tracking format")
    if parts[2:4] not in (["tcp", "6"], ["udp", "17"]):
        return None
    if len(parts) < 13:
        raise ValueError("Incomplete connection tracking tuple")
    protocol = parts[2]
    timeout = decimal(parts[4], 0xffffffff)
    state = parts[5] if protocol == "tcp" else (
        "UNREPLIED" if "[UNREPLIED]" in parts else "ASSURED" if "[ASSURED]" in parts else "TRACKED"
    )
    if state not in (TCP_STATES if protocol == "tcp" else UDP_STATES):
        raise ValueError("Invalid protocol state")
    fields = [t.split("=", 1) for t in parts[5:] if t.startswith(("src=", "dst=", "sport=", "dport="))]
    if [key for key, _ in fields] != ["src", "dst", "sport", "dport"] * 2:
        raise ValueError("Invalid connection tuple")
    vals = [value for _, value in fields]
    s, d, rs, rd = (ip.IPv4Address(vals[i]) for i in (0, 1, 4, 5))
    ports = [decimal(vals[i], 65535) for i in (2, 3, 6, 7)]
    if not all(ports) or not all(map(monitorable, (s, d, rs, rd))):
        return None  # Broadcast, multicast, loopback and non-unicast transport are outside scope.
    inside, local, protected = scope
    if s in local or rs in local or any(v in n for n in protected for v in (s, d, rs, rd)):
        # No appliance-originated/terminated traffic or management segment traffic.
        return None
    if not any(s in n or rs in n for n in inside):
        return None

    def endpoint(addr, port):
        if any(addr in network for network in inside):
            return {"address": str(addr), "port": port}
        return None  # Redact all endpoints (including NAT addresses) outside monitored segments.

    return {"protocol": protocol, "state": state, "timeout_seconds": timeout,
            "original": {"source": endpoint(s, ports[0]), "destination": endpoint(d, ports[1])},
            "reply": {"source": endpoint(rs, ports[2]), "destination": endpoint(rd, ports[3])}}


def parse_dump(raw, scope):
    rows = []
    for line in raw.split(b"\n"):
        row = parse_row(line, scope)
        if row is None:
            continue
        if len(rows) == MAX_ROWS:
            return rows, True
        rows.append(row)
    return rows, False


def snapshot(state, rows=(), truncated=False, sampled_at=None):
    return {"schema": 1, "state": state, "scope": SCOPE, "rows": list(rows),
            "truncated": truncated, "sampled_at": sampled_at}


class SessionMonitor:
    def __init__(self, read=dump, clock=time.monotonic, wall=time.time):
        self.read = read
        self.clock = clock
        self.wall = wall
        self.cached = None

    def reply(self, request, active, config, inventory, maintenance=False):
        if request != {"action": ACTION}:
            return {"ok": False}
        if maintenance or not active:
            self.cached = None
            return {"ok": True, "snapshot": snapshot("unavailable" if maintenance else "disabled")}
        try:
            scope = scope_for(config, inventory)
        except (OSError, ValueError, TypeError, KeyError):
            self.cached = None
            return {"ok": True, "snapshot": snapshot("unavailable")}
        if not scope[0]:
            self.cached = None
            return {"ok": True, "snapshot": snapshot("disabled")}
        now = self.clock()
        if self.cached and self.cached[0] == scope and 0 <= now - self.cached[1] < CACHE_SECONDS:
            return {"ok": True, "snapshot": self.cached[2]}
        try:
            raw, capped = self.read()
            rows, overflow = parse_dump(raw, scope)
            result = snapshot("ok", rows, capped or overflow, int(self.wall()))
        except (OSError, ValueError, subprocess.SubprocessError):
            result = snapshot("unavailable")  # Do not expose local errors, raw lines, or previous data.
        self.cached = (scope, self.clock(), result)
        return {"ok": True, "snapshot": result}


def validate_snapshot(data):
    """Validate egress structure before the unprivileged WebUI/JSON emits it."""
    if (type(data) is not dict or set(data) != {"schema", "state", "scope", "rows", "truncated", "sampled_at"}
            or type(data["schema"]) is not int or data["schema"] != 1 or data["scope"] != SCOPE
            or data["state"] not in ("ok", "disabled", "unavailable") or type(data["truncated"]) is not bool
            or type(data["rows"]) is not list or len(data["rows"]) > MAX_ROWS):
        raise ValueError("Invalid session snapshot")
    if data["state"] != "ok":
        if data["rows"] or data["truncated"] or data["sampled_at"] is not None:
            raise ValueError("Invalid inactive snapshot")
        return data
    if type(data["sampled_at"]) is not int or not 0 <= data["sampled_at"] <= 253402300799:
        raise ValueError("Invalid session timestamp")
    for row in data["rows"]:
        if type(row) is not dict or set(row) != {"protocol", "state", "timeout_seconds", "original", "reply"}:
            raise ValueError("Invalid session row")
        states = TCP_STATES if row["protocol"] == "tcp" else UDP_STATES if row["protocol"] == "udp" else ()
        if (not isinstance(row["state"], str) or row["state"] not in states
                or type(row["timeout_seconds"]) is not int or not 0 <= row["timeout_seconds"] <= 0xffffffff):
            raise ValueError("Invalid session protocol or timeout")
        for direction in ("original", "reply"):
            pair = row[direction]
            if type(pair) is not dict or set(pair) != {"source", "destination"}:
                raise ValueError("Invalid session tuple")
            for end in pair.values():
                if end is None:
                    continue
                if (type(end) is not dict or set(end) != {"address", "port"} or type(end["address"]) is not str
                        or str(address(end["address"])) != end["address"]
                        or type(end["port"]) is not int or not 1 <= end["port"] <= 65535):
                    raise ValueError("Invalid endpoint")
        if row["original"]["source"] is None and row["reply"]["source"] is None:
            raise ValueError("No visible session source")
    return data
