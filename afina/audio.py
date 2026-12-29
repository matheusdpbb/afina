"""Leitura e controle do áudio do Windows para o mixer: aparelhos e programas."""
import logging
import os
import warnings
from dataclasses import dataclass

from comtypes import CLSCTX_ALL

from .routing import Router

OUTPUT, INPUT = 0, 1
ACTIVE, EXPIRED = 1, 2
SYSTEM_SOUNDS = "Sons do sistema"
log = logging.getLogger("Afina")


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    default: bool


@dataclass(frozen=True)
class App:
    pid: int
    name: str  # nome do .exe, ou SYSTEM_SOUNDS
    path: str


def _enumerator():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetDeviceEnumerator()


def _interface(device, interface):
    return device.Activate(interface._iid_, CLSCTX_ALL, None).QueryInterface(interface)


class Mixer:
    """Mantém as interfaces abertas entre duas listagens; `refresh` as renova."""

    def __init__(self):
        self.router = Router()
        self.volumes, self.meters, self.sessions = {}, {}, {}

    def refresh(self):
        """(saídas, entradas, programas) como estão agora."""
        self.volumes, self.meters, self.sessions = {}, {}, {}
        with warnings.catch_warnings():  # o pycaw avisa sobre propriedades ilegíveis
            warnings.simplefilter("ignore")
            outputs, inputs = self._devices(OUTPUT), self._devices(INPUT)
        return outputs, inputs, self._apps(outputs)

    def _devices(self, flow):
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume, IAudioMeterInformation
        enumerator = _enumerator()
        try:
            current = enumerator.GetDefaultAudioEndpoint(flow, 1).GetId()
        except Exception:  # nenhum aparelho desse tipo
            current = ""
        found = []
        collection = enumerator.EnumAudioEndpoints(flow, ACTIVE)
        for index in range(collection.GetCount()):
            device = collection.Item(index)
            try:
                identifier = device.GetId()
                name = AudioUtilities.CreateDevice(device).FriendlyName or "Aparelho sem nome"
                self.volumes[identifier] = _interface(device, IAudioEndpointVolume)
                self.meters[identifier] = _interface(device, IAudioMeterInformation)
            except Exception:  # aparelho saindo no meio da leitura
                log.warning("Aparelho ignorado", exc_info=True)
                continue
            found.append(Device(identifier, name, identifier == current))
        return sorted(found, key=lambda d: (not d.default, d.name.lower()))  # a em uso primeiro

    def _apps(self, outputs):
        from pycaw.pycaw import (IAudioMeterInformation, IAudioSessionControl2,
                                 IAudioSessionManager2, ISimpleAudioVolume)
        enumerator, apps = _enumerator(), {}
        for output in outputs:
            try:
                manager = _interface(enumerator.GetDevice(output.id), IAudioSessionManager2)
                sessions = manager.GetSessionEnumerator()
                for index in range(sessions.GetCount()):
                    control = sessions.GetSession(index).QueryInterface(IAudioSessionControl2)
                    app = self._describe(control)
                    if app is None:
                        continue
                    apps.setdefault(app.name, app)
                    self.sessions.setdefault(app.name, []).append((
                        control.QueryInterface(ISimpleAudioVolume),
                        control.QueryInterface(IAudioMeterInformation)))
            except Exception:
                log.warning("Sessões ilegíveis em %s", output.name, exc_info=True)
        return sorted(apps.values(), key=lambda a: (a.name == SYSTEM_SOUNDS, a.name.lower()))

    @staticmethod
    def _describe(control) -> App | None:
        import psutil
        if control.GetState() == EXPIRED:
            return None
        if control.IsSystemSoundsSession() == 0:
            return App(0, SYSTEM_SOUNDS, "")
        pid = control.GetProcessId()
        if pid == os.getpid():
            return None
        try:
            process = psutil.Process(pid)
            name = process.name()
        except psutil.Error:  # o programa já fechou
            return None
        try:
            return App(pid, name, process.exe())
        except psutil.Error:  # programa protegido: fica sem ícone
            return App(pid, name, "")

    # ---------- aparelhos ----------
    def device_volume(self, device_id) -> float:
        return float(self.volumes[device_id].GetMasterVolumeLevelScalar())

    def set_device_volume(self, device_id, level: float):
        self.volumes[device_id].SetMasterVolumeLevelScalar(level, None)

    def device_muted(self, device_id) -> bool:
        return bool(self.volumes[device_id].GetMute())

    def set_device_muted(self, device_id, muted: bool):
        self.volumes[device_id].SetMute(muted, None)

    def device_peak(self, device_id) -> float:
        return float(self.meters[device_id].GetPeakValue())

    def make_default(self, device_id):
        from pycaw.pycaw import AudioUtilities, ERole
        AudioUtilities.SetDefaultDevice(device_id, [ERole.eConsole, ERole.eMultimedia,
                                                    ERole.eCommunications])

    # ---------- programas ----------
    def app_volume(self, name) -> float:
        return float(self.sessions[name][0][0].GetMasterVolume())

    def set_app_volume(self, name, level: float):
        for volume, _ in self.sessions[name]:
            volume.SetMasterVolume(level, None)

    def app_muted(self, name) -> bool:
        return bool(self.sessions[name][0][0].GetMute())

    def set_app_muted(self, name, muted: bool):
        for volume, _ in self.sessions[name]:
            volume.SetMute(muted, None)

    def app_peak(self, name) -> float:
        return max((float(meter.GetPeakValue()) for _, meter in self.sessions[name]), default=0.0)

    def app_output(self, app: App) -> str:
        return self.router.get(app.pid) if app.pid else ""

    def set_app_output(self, app: App, device_id: str) -> bool:
        return bool(app.pid) and self.router.set(app.pid, device_id)
