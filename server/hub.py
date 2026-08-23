"""Keeps track of every connected device and routes skill calls to them."""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from . import config
from shared import protocol

log = logging.getLogger("hub")


@dataclass
class Device:
    device_id: str
    name: str
    platform: str
    skills: list[dict]
    ws: Any
    pending: dict[str, asyncio.Future] = field(default_factory=dict)

    def skill(self, name: str) -> Optional[dict]:
        return next((s for s in self.skills if s["name"] == name), None)


class Hub:
    def __init__(self):
        self._devices: dict[str, Device] = {}
        self.events: list[dict] = []  # recent unsolicited device events

    # ---- membership ----------------------------------------------------

    async def join(self, device: Device) -> None:
        old = self._devices.get(device.device_id)
        if old is not None:
            # A reconnect from the same device supersedes the stale socket.
            await self._fail_pending(old, "device reconnected")
        self._devices[device.device_id] = device
        log.info("device joined: %s (%s) with %d skills",
                 device.name, device.platform, len(device.skills))

    async def leave(self, device_id: str) -> None:
        device = self._devices.pop(device_id, None)
        if device is not None:
            await self._fail_pending(device, "device disconnected")
            log.info("device left: %s", device.name)

    async def _fail_pending(self, device: Device, reason: str) -> None:
        for future in device.pending.values():
            if not future.done():
                future.set_exception(RuntimeError(reason))
        device.pending.clear()

    def get(self, device_id: str) -> Optional[Device]:
        return self._devices.get(device_id)

    def connected(self) -> list[Device]:
        return list(self._devices.values())

    def catalog(self) -> list[dict]:
        """Every skill on every connected device, tagged with its owner."""
        return [
            {**skill, "device_id": d.device_id, "device_name": d.name}
            for d in self._devices.values()
            for skill in d.skills
        ]

    # ---- calling into a device ----------------------------------------

    async def invoke(self, device_id: str, skill: str, args: dict) -> dict:
        """Run a skill on a device and wait for its result."""
        device = self._devices.get(device_id)
        if device is None:
            return {"ok": False, "error": f"device '{device_id}' is not connected"}
        if device.skill(skill) is None:
            return {"ok": False, "error": f"'{device.name}' has no skill '{skill}'"}

        # A skill may declare that it needs longer than the default. Nothing
        # else may: the timeout is what stops a wedged device from holding the
        # owner's request open forever, so it is read from the advertised spec
        # rather than from the call.
        spec = device.skill(skill) or {}
        timeout = float(spec.get("timeout") or config.INVOKE_TIMEOUT)

        req_id = uuid.uuid4().hex
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        device.pending[req_id] = future
        try:
            await device.ws.send_json({
                "type": protocol.INVOKE,
                "req_id": req_id,
                "skill": skill,
                "args": args,
            })
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            return {"ok": False, "error": f"'{skill}' timed out on {device.name}"}
        except Exception as exc:  # socket died mid-call
            return {"ok": False, "error": str(exc)}
        finally:
            device.pending.pop(req_id, None)

    def resolve(self, device_id: str, req_id: str, payload: dict) -> None:
        """Hand a result that just arrived back to whoever is awaiting it."""
        device = self._devices.get(device_id)
        if device is None:
            return
        future = device.pending.get(req_id)
        if future is not None and not future.done():
            future.set_result(payload)

    def record_event(self, device: Device, name: str, data: dict) -> None:
        self.events.append({"device": device.name, "name": name, "data": data})
        del self.events[:-50]  # keep only the tail
