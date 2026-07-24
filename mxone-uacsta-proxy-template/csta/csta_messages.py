from __future__ import annotations

from dataclasses import dataclass


XML_DECL = '<?xml version="1.0" encoding="UTF-8"?>'
ED4_NS = "http://www.ecma-international.org/standards/ecma-323/csta/ed4"
ED6_NS = "http://www.ecma-international.org/standards/ecma-323/csta/ed6"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
XSD_NS = "http://www.w3.org/2001/XMLSchema"


@dataclass(frozen=True)
class OutgoingMessage:
    name: str
    xml: str
    description: str = ""


def get_switching_function_devices(device: str) -> str:
    return (
        f'{XML_DECL}<GetSwitchingFunctionDevices xmlns="{ED4_NS}"> '
        f'<requestedDeviceID typeOfNumber="dialingNumber">{device}</requestedDeviceID> '
        "</GetSwitchingFunctionDevices>"
    )


def system_register() -> str:
    return (
        f'{XML_DECL}<SystemRegister xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        "<requestTypes><systemStatus>1</systemStatus></requestTypes>"
        "<requestedStatusFilter><disabled>1</disabled></requestedStatusFilter>"
        "</SystemRegister>"
    )


def request_system_status(register_id: int | str = 0) -> str:
    return (
        f'{XML_DECL}<RequestSystemStatus xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f"<sysStatRegisterID>{register_id}</sysStatRegisterID>"
        "</RequestSystemStatus>"
    )


def get_switching_function_caps() -> str:
    return (
        f'{XML_DECL}<GetSwitchingFunctionCaps xmlns:xsd="{XSD_NS}" '
        f'xmlns:xsi="{XSI_NS}" xmlns="{ED6_NS}" />'
    )


def monitor_start(device: str, *, full_filter: bool = False) -> str:
    base = (
        f'{XML_DECL}<MonitorStart xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<monitorObject xmlns:xsi="{XSI_NS}"><deviceObject xsi:type="Number">'
        f"{_xml_text(device)}</deviceObject></monitorObject>"
    )
    if not full_filter:
        return base + "</MonitorStart>"
    return (
        base
        + "<requestedMonitorFilter><callcontrol>"
        "<bridged>true</bridged><callCleared>true</callCleared>"
        "<conferenced>true</conferenced><connectionCleared>true</connectionCleared>"
        "<delivered>true</delivered><digitsDialed>true</digitsDialed>"
        "<diverted>true</diverted><established>true</established>"
        "<failed>true</failed><held>true</held>"
        "<networkCapabilitiesChanged>true</networkCapabilitiesChanged>"
        "<networkReached>true</networkReached><offered>true</offered>"
        "<originated>true</originated><queued>true</queued>"
        "<retrieved>true</retrieved><serviceInitiated>true</serviceInitiated>"
        "<transferred>true</transferred></callcontrol><logicaldevicefeature>"
        "<doNotDisturb>true</doNotDisturb><forwarding>true</forwarding>"
        "</logicaldevicefeature><maintenance><backInService>false</backInService>"
        "<outOfService>true</outOfService></maintenance></requestedMonitorFilter>"
        "</MonitorStart>"
    )


def monitor_start_device_number(device: str) -> str:
    return (
        f'{XML_DECL}<MonitorStart xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<monitorObject xmlns:xsi="{XSI_NS}">'
        f'<deviceObject typeOfNumber="deviceNumber">{_xml_text(device)}</deviceObject>'
        "</monitorObject></MonitorStart>"
    )


def get_agent_state(device: str, acd_group: str = "") -> str:
    return (
        f'{XML_DECL}<GetAgentState xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f"<device>{device}</device>"
        f'<acdGroup xmlns:xsi="{XSI_NS}" xsi:type="Number">{acd_group}</acdGroup>'
        "</GetAgentState>"
    )


def snapshot_device(device: str) -> str:
    return (
        f'{XML_DECL}<SnapshotDevice xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<snapshotObject xsi:type="Number">{_xml_text(device)}</snapshotObject>'
        "</SnapshotDevice>"
    )


def snapshot_device_number(device: str) -> str:
    return (
        f'{XML_DECL}<SnapshotDevice xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<snapshotObject typeOfNumber="deviceNumber">{_xml_text(device)}</snapshotObject>'
        "</SnapshotDevice>"
    )


def get_do_not_disturb(device: str) -> str:
    return (
        f'{XML_DECL}<GetDoNotDisturb  xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<device typeOfNumber="dialingNumber">{_xml_text(device)}</device>'
        "</GetDoNotDisturb >"
    )


def get_message_waiting_indicator(device: str) -> str:
    return (
        f'{XML_DECL}<GetMessageWaitingIndicator  xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<device typeOfNumber="dialingNumber">{_xml_text(device)}</device>'
        "</GetMessageWaitingIndicator>"
    )


def get_forwarding(device: str) -> str:
    return (
        f'{XML_DECL}<GetForwarding xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<device xmlns:xsi="{XSI_NS}" xsi:type="Number">{_xml_text(device)}</device>'
        "</GetForwarding>"
    )


def get_logical_device_information(device: str) -> str:
    # The pcap request intentionally omits xmlns:xsi while using xsi:type.
    return (
        f'{XML_DECL}<GetLogicalDeviceInformation xmlns="{ED4_NS}"> '
        f'<device xsi:type="Number">{_xml_text(device)}</device>'
        "</GetLogicalDeviceInformation>"
    )


def startup_messages(device: str = "9388", physical_devices: list[str] | None = None) -> list[OutgoingMessage]:
    physicals = physical_devices or [
        f"N<{device}!4>",
        f"N<{device}!3>",
        f"N<{device}!2>",
    ]
    messages = [
        OutgoingMessage("GetSwitchingFunctionDevices", get_switching_function_devices("00000")),
        OutgoingMessage("SystemRegister", system_register()),
        OutgoingMessage("RequestSystemStatus", request_system_status(0), "first captured status request"),
        OutgoingMessage("RequestSystemStatus", request_system_status(0), "second captured status request"),
        OutgoingMessage("GetSwitchingFunctionCaps", get_switching_function_caps()),
        OutgoingMessage("GetSwitchingFunctionDevices", get_switching_function_devices(device)),
    ]
    messages.extend(
        OutgoingMessage("MonitorStart", monitor_start(physical), physical)
        for physical in physicals
    )
    messages.append(OutgoingMessage("MonitorStart", monitor_start(device, full_filter=True), device))
    return messages


def _xml_text(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
