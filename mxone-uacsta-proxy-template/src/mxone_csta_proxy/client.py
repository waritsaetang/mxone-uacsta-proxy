"""High-level MX-ONE CSTA client."""
from .transport import CstaTransport
from .packet import hex_dump
from . import messages

class InvokeManager:
    def __init__(self, start: int = 17):
        self.value = start
    def next(self) -> int:
        current = self.value
        self.value += 1
        return current

class CstaClient:
    def __init__(self, host: str, port: int = 8882, invoke_start: int = 17):
        self.transport = CstaTransport(host, port)
        self.invoke = InvokeManager(invoke_start)

    def connect(self) -> None:
        self.transport.connect()

    def close(self) -> None:
        self.transport.close()

    def request(self, xml: str):
        invoke_id = self.invoke.next()
        sent = self.transport.send_xml(invoke_id, xml)
        print("\n========== SEND ==========")
        print(hex_dump(sent))
        packet = self.transport.recv_packet()
        print("\n========== RECV ==========")
        print(hex_dump(packet.raw))
        print(packet.xml)
        return packet

    def get_switching_devices(self, device_id: str):
        return self.request(messages.xml_get_switching_devices(device_id))

    def system_register(self):
        return self.request(messages.xml_system_register())

    def request_system_status(self, register_id: str = "0"):
        return self.request(messages.xml_request_system_status(register_id))

    def monitor_start(self, device_object: str):
        return self.request(messages.xml_monitor_start_device(device_object))
