import json
import logging
import re
from datetime import datetime, timedelta

from .store import DATA, write

MODES = ["恒湿", "强力", "睡眠", "风干", "清洗"]


def validate(rows):
    if not isinstance(rows, list):
        raise ValueError("计划格式错误")
    times = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"at", "mode", "enabled"}:
            raise ValueError("计划格式错误")
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(row["at"])):
            raise ValueError("时间无效")
        if type(row["mode"]) is not int or row["mode"] not in range(4) or type(row["enabled"]) is not bool:
            raise ValueError("模式无效")
        if row["at"] in times:
            raise ValueError("时间重复")
        times.add(row["at"])
    return sorted(rows, key=lambda row: row["at"])


class Schedule:
    def __init__(self, path=DATA / "config.json"):
        self.path = path
        self.retry = 0
        if path.exists():
            self.data = json.loads(path.read_bytes())
        else:
            self.data = dict(power=False, kiosk=False, unlock=False, plans=[],
                             since=datetime.now().timestamp(), history=[])
            self.save()

    def save(self):
        write(self.path, json.dumps(self.data, ensure_ascii=False, indent=2).encode())

    def update(self, key, value):
        if key == "plans":
            value = validate(value)
            self.skip()
        elif key not in ("power", "kiosk", "unlock") or type(value) is not bool:
            raise ValueError("设置无效")
        self.data[key] = value
        self.save()

    def skip(self):
        self.data["since"] = datetime.now().timestamp()
        self.retry = 0

    def slots(self, now):
        times = []
        for row in self.data["plans"]:
            if row["enabled"]:
                at = datetime.combine(now.date(), datetime.strptime(row["at"], "%H:%M").time())
                times.extend((at + timedelta(days=i), row["mode"]) for i in (-1, 0, 1))
        return sorted(times)

    def next(self, now):
        for at, mode in self.slots(now):
            if at > now:
                return dict(at=at.strftime("%H:%M"), mode=mode)

    async def tick(self, now, apply):
        for at, mode in reversed(self.slots(now)):
            if not self.data["since"] < at.timestamp() <= now.timestamp():
                continue
            if now.timestamp() < self.retry:
                return
            history = self.data["history"]
            stamp = at.isoformat(timespec="minutes")
            if not history or history[0]["at"] != stamp:
                history.insert(0, dict(at=stamp, mode=mode, result="执行中"))
                del history[20:]
            try:
                await apply("mode", mode)
                result = "已执行"
                self.data["since"] = at.timestamp()
                self.retry = 0
            except (OSError, RuntimeError) as e:
                result = str(e)
                self.retry = now.timestamp() + 60
            if history[0].get("result") != result:
                history[0].update(result=result, updated=now.strftime("%H:%M"))
                logging.info("计划 %s %s: %s", stamp, MODES[mode], result)
                self.save()
            return
