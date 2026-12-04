"""Read APFS directory entries and named attributes with TSK's Windows CLI."""

from __future__ import annotations

import base64
import csv
import io
import json
import locale
import os
import plistlib
import re
import subprocess
import tempfile
import threading
import unicodedata
from xml.parsers.expat import ExpatError
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


TOOLS = ("mmls", "pstat", "fls", "istat", "icat")
PREVIEW_LIMIT = 1024 * 1024
FILE_BUDGET = 4 * PREVIEW_LIMIT
TZ8 = timezone(timedelta(hours=8))


class ViewerError(Exception):
    pass


class Cancelled(Exception):
    pass


def console_text(data):
    # Windows builds using the narrow C runtime print names in the ANSI code page.
    encoding = "mbcs" if os.name == "nt" else locale.getencoding()
    return data.decode(encoding, errors="replace")


def tool_directory(path):
    if not path or not Path(path).is_absolute():
        raise ViewerError("请选择本机 TSK 文件夹的完整路径。")
    for folder in (Path(path), Path(path) / "bin"):
        if all((folder / (name + ".exe")).is_file() for name in TOOLS):
            return folder.resolve()
    raise ViewerError("目录中缺少所需的 TSK 程序。请选择 Sleuth Kit 的 bin 目录。")


@dataclass(frozen=True)
class Volume:
    offset: int
    sector_size: int
    block: int
    uuid: str
    name: str
    role: str
    encrypted: bool


@dataclass(frozen=True)
class Entry:
    name: str
    inode: str
    directory: bool
    deleted: bool


@dataclass(frozen=True)
class Attribute:
    name: str
    address: str
    size: int
    storage: str


@dataclass
class Value:
    attr: Attribute
    status: str
    raw: bytes | None = None
    decoded: object = None
    format: str = ""
    note: str = ""


@dataclass
class Finding:
    path: str
    inode: str
    values: list[Value]
    istat: str
    commands: list
    observed_utc: str


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Job:
    """One cancellable request. One active TSK process at a time per request."""

    def __init__(self, folder, notify=lambda item: None):
        self.folder = Path(folder)
        self.notify = notify
        self.history = []
        self._lock = threading.Lock()
        self._proc = None
        self._cancelled = threading.Event()

    def check(self):
        if self._cancelled.is_set():
            raise Cancelled()

    def cancel(self):
        self._cancelled.set()
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.kill()

    def run(self, tool, args, *, sink=None, consume=None, partial=False):
        command = [str(self.folder / (tool + ".exe")), *map(str, args)]
        when = utcnow()
        with tempfile.TemporaryFile() as errfile:
            with self._lock:
                self.check()
                try:
                    proc = subprocess.Popen(
                        command, stdout=sink if sink is not None else subprocess.PIPE,
                        stderr=errfile, stdin=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except OSError as exc:
                    raise ViewerError(f"无法启动 {tool}：{exc}") from exc
                self._proc = proc
            stopped = False
            try:
                if consume is not None:
                    for line in proc.stdout:
                        self.check()
                        if consume(line):
                            stopped = True
                            proc.kill()
                            break
                    data = b""
                    proc.wait()
                else:
                    data = proc.communicate()[0] or b""
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                if proc.stdout is not None:
                    proc.stdout.close()
                with self._lock:
                    self._proc = None
                errfile.seek(0)
                error = console_text(errfile.read(32768)).strip()
                item = {"time_utc": when, "argv": command, "exit_code": proc.returncode,
                        "stderr": error, "cancelled": self._cancelled.is_set(),
                        "result_limit": stopped}
                self.history.append(item)
                self.notify(item)
        self.check()
        if proc.returncode and not (partial or stopped):
            raise ViewerError(error or f"{tool} 退出码 {proc.returncode}，未取得完整结果。")
        return data, proc.returncode, error


def parse_volumes(text, offset, sector_size):
    sections = re.split(r"(?m)^.*?\+-> Volume\s+([\da-fA-F-]{36})\s*$", text)
    result = []
    for uid, body in zip(sections[1::2], sections[2::2]):
        block = re.search(r"APSB Block Number:\s*(\d+)", body)
        label = re.search(r"Name \(Role\):[ \t]*(.*?)\s*\(([^()\r\n]*)\)\s*$", body, re.M)
        if block and label:
            result.append(Volume(offset, sector_size, int(block[1]), uid, label[1], label[2],
                                 bool(re.search(r"Encrypted:\s*Yes", body, re.I))))
    return result


def discover(job, image):
    if not Path(image).is_file():
        raise ViewerError(f"找不到镜像文件：{image}")
    version = console_text(job.run("fls", ["-V"])[0]).strip()
    layout = console_text(job.run("mmls", [image], partial=True)[0])
    unit = re.search(r"Units are in (\d+)-byte sectors", layout)
    sector_size = int(unit[1]) if unit else 512
    starts = re.findall(r"(?m)^\s*\d+:\s+[\d:]+\s+(\d+)\s+\d+\s+\d+\s+", layout)
    offsets = list(dict.fromkeys(int(start) for start in starts)) or [0]
    volumes, warnings = [], []
    for offset in offsets:
        data, rc, error = job.run("pstat", ["-b", sector_size, "-o", offset, image], partial=True)
        out = console_text(data)
        found = parse_volumes(out, offset, sector_size)
        volumes.extend(found)
        if rc and (found or "Type: APFS" in out):
            warnings.append(f"扇区 {offset} 的卷列表可能不完整。{error}")
    if not volumes:
        raise ViewerError("没有识别到可浏览的 APFS 卷。请在命令记录中查看 mmls 和 pstat 的输出错误。")
    return volumes, warnings, version


ENTRY = re.compile(r"^([^\s/]+)/([^\s]+)\s+(\*\s+)?(\d+)(?:-\d+-\d+)?(?:\(realloc\))?:\t(.*)$")
ATTR = re.compile(r"^Type:\s*ExATTR\s*\((\d+-\d+)\)\s+Name:\s*(.*?)\s+"
                  r"(Non-Resident|Resident)\s+size:\s*(\d+)", re.M | re.I)


def parse_entry(line):
    match = ENTRY.match(console_text(line.rstrip(b"\r\n")))
    if match:
        return Entry(match[5], match[4], "d" in (match[1], match[2]), bool(match[3]))


def parse_attrs(info):
    attrs = [Attribute(m[2], m[1], int(m[4]), m[3]) for m in ATTR.finditer(info)]
    listed = len(re.findall(r"(?im)^Type:\s*ExATTR\b", info))
    if listed != len(attrs):
        raise ViewerError("TSK 返回了未识别的 ExATTR 行，无法可靠列出属性。")
    return attrs


def plist_value(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc).isoformat()
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode()}
    if isinstance(value, plistlib.UID):
        return {"UID": value.data}
    if isinstance(value, dict):
        return {str(k): plist_value(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plist_value(v) for v in value]
    return value


def decode_attr(name, data):
    if name == "com.apple.quarantine":
        fields = data.rstrip(b"\0\r\n").decode("utf-8").split(";")
        if len(fields) < 3 or not re.fullmatch(r"[\da-fA-F]+", fields[0]):
            raise ValueError("未识别的 quarantine 字段格式")
        result = {"flags_hex": fields[0], "timestamp_hex": fields[1], "agent": fields[2]}
        if fields[1]:
            instant = datetime.fromtimestamp(int(fields[1], 16), timezone.utc)
            result.update(time_utc=instant.isoformat(), time_utc8=instant.astimezone(TZ8).isoformat())
        if len(fields) >= 4:
            result["event_uuid"] = fields[3]
        if len(fields) > 4:
            result["extra_fields"] = fields[4:]
        return "quarantine", result
    if data.startswith(b"bplist00") or data.lstrip().startswith((b"<?xml", b"<plist")):
        return "plist", plist_value(plistlib.loads(data))
    try:
        text = data.decode("utf-8")
        if all(c.isprintable() or c in "\t\n\r" for c in text):
            return "text", text
    except UnicodeDecodeError:
        pass
    return "binary", None


def folded(text):
    return unicodedata.normalize("NFC", text).casefold()


class Reader:
    def __init__(self, image, volume, version):
        self.image, self.volume, self.version = str(image), volume, version
        self.args = ["-b", volume.sector_size, "-o", volume.offset, "-P", "apfs",
                     "-B", volume.block, self.image]
        self._dirs = OrderedDict()
        self._lock = threading.Lock()

    def entries(self, job, inode=None):
        job.check()
        with self._lock:
            if inode in self._dirs:
                self._dirs.move_to_end(inode)
                return self._dirs[inode]
        tail = [inode] if inode is not None else []
        data = job.run("fls", [*self.args, *tail])[0]
        entries = [entry for line in data.split(b"\n") if (entry := parse_entry(line))]
        if data.strip() and not entries:
            raise ViewerError("目录有输出，但未能识别 TSK 的目录行。")
        entries.sort(key=lambda e: (not e.directory, folded(e.name), e.deleted))
        with self._lock:
            self._dirs[inode] = entries
            if len(self._dirs) > 96:
                self._dirs.popitem(last=False)
        return entries

    def locate(self, job, path):
        parts = [part for part in path.split("/") if part]
        names, parent, selected = [], None, None
        for index, part in enumerate(parts):
            entries = self.entries(job, parent)
            matches = [e for e in entries if e.name == part and not e.deleted]
            if not matches:
                matches = [e for e in entries if folded(e.name) == folded(part) and not e.deleted]
            if len(matches) != 1:
                raise ViewerError(f"路径无法唯一定位到「{part}」。可在目录列表中按 inode 选择。")
            item = matches[0]
            if item.directory:
                names.append(item.name)
                parent = item.inode
            elif index == len(parts) - 1:
                selected = item
            else:
                raise ViewerError(f"「{part}」是文件，无法继续进入。")
        return "/" + "/".join(names), parent, self.entries(job, parent), selected

    def search(self, job, inode, query, limit=500):
        results = []
        needle = folded(query)

        def collect(line):
            entry = parse_entry(line)
            if entry and needle in folded(entry.name.rsplit("/", 1)[-1]):
                if len(results) == limit:
                    return True
                results.append(entry)
            return False

        tail = [inode] if inode is not None else []
        _, code, error = job.run("fls", ["-r", "-p", *self.args, *tail], consume=collect, partial=True)
        if job.history[-1]["result_limit"]:
            note = f"匹配超过 {limit} 条，仅列出前 {limit} 条。"
        elif code:
            note = f"扫描未完成，已保留匹配项。{error or code}"
        else:
            note = ""
        return results, note

    def inspect(self, job, path, inode):
        info = console_text(job.run("istat", ["-r", *self.args, inode])[0])
        attrs = parse_attrs(info)
        values, used = [], 0
        attrs.sort(key=lambda a: a.name != "com.apple.quarantine")
        for attr in attrs:
            job.check()
            if attr.size > PREVIEW_LIMIT or used + attr.size > FILE_BUDGET:
                values.append(Value(attr, "deferred", note="超过自动预览大小，可导出原始属性。"))
                continue
            try:
                data = job.run("icat", [*self.args, f"{inode}-{attr.address}"])[0]
                self.verify(attr, len(data))
            except ViewerError as exc:
                values.append(Value(attr, "error", note=str(exc)))
                continue
            used += len(data)
            value = Value(attr, "read", raw=data)
            try:
                value.format, value.decoded = decode_attr(attr.name, data)
            except (ValueError, OverflowError, OSError, TypeError, RecursionError,
                    IndexError, KeyError, ExpatError, plistlib.InvalidFileException) as exc:
                value.format, value.note = "binary", f"格式解析失败，已保留原始值。{exc}"
            values.append(value)
        return Finding(path, inode, values, info, list(job.history), utcnow())

    @staticmethod
    def verify(attr, count):
        if count != attr.size:
            raise ViewerError(f"长度校验失败：istat 列出 {attr.size} 字节，icat 读出 {count} 字节。")

    def export_raw(self, job, finding, value, destination):
        guard_destination(self.image, destination)
        with atomic_file(destination) as out:
            if value.raw is None:
                job.run("icat", [*self.args, f"{finding.inode}-{value.attr.address}"], sink=out)
            else:
                out.write(value.raw)
            self.verify(value.attr, out.tell())
            job.check()


@contextmanager
def atomic_file(path):
    temp = tempfile.NamedTemporaryFile(dir=Path(path).parent, delete=False)
    try:
        with temp:
            yield temp
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def guard_destination(image, destination):
    source, target = Path(image).resolve(), Path(destination).resolve()
    segment = re.fullmatch(r"\.(?:ex|lx|e|l)(?:\d\d|[a-z]{2})|\.\d{3}", target.suffix, re.I)
    if source == target or (source.parent == target.parent and
                            source.stem.casefold() == target.stem.casefold() and segment):
        raise ViewerError("请选择与证据镜像及其分段不同的导出文件。")


def report(reader, finding, kind):
    result = {"image": reader.image, "volume": asdict(reader.volume), "path": finding.path,
              "inode": finding.inode, "tsk_version": reader.version, "read_utc": finding.observed_utc,
              "attributes": [], "commands": finding.commands, "istat": finding.istat}
    for v in finding.values:
        result["attributes"].append({**asdict(v.attr), "status": v.status, "format": v.format,
            "decoded": v.decoded, "raw_base64": None if v.raw is None else base64.b64encode(v.raw).decode(),
            "note": v.note})
    if kind == "json":
        return json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8")
    buffer = io.StringIO(newline="")
    fields = ["image", "volume_uuid", "offset", "sector_size", "block", "path", "inode",
              "name", "address", "size", "storage", "status", "format", "decoded", "raw_base64", "note"]
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    common = dict(image=reader.image, volume_uuid=reader.volume.uuid, offset=reader.volume.offset,
                  sector_size=reader.volume.sector_size, block=reader.volume.block,
                  path=finding.path, inode=finding.inode)
    for attr in result["attributes"]:
        writer.writerow({**common, **attr, "decoded": json.dumps(attr["decoded"], ensure_ascii=False)})
    return buffer.getvalue().encode("utf-8-sig")
