"""XML message builders."""
NS = "http://www.ecma-international.org/standards/ecma-323/csta/ed4"
XSI = "http://www.w3.org/2001/XMLSchema-instance"

def xml_get_switching_devices(device_id: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<GetSwitchingFunctionDevices xmlns="{NS}"> '
        f'<requestedDeviceID typeOfNumber="dialingNumber">{device_id}</requestedDeviceID> '
        '</GetSwitchingFunctionDevices>'
    )

def xml_system_register() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<SystemRegister xmlns="{NS}" xmlns:xsi="{XSI}">'
        '<requestTypes><systemStatus>1</systemStatus></requestTypes>'
        '<requestedStatusFilter><disabled>1</disabled></requestedStatusFilter>'
        '</SystemRegister>'
    )

def xml_request_system_status(register_id: str = "0") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<RequestSystemStatus xmlns="{NS}" xmlns:xsi="{XSI}">'
        f'<sysStatRegisterID>{register_id}</sysStatRegisterID>'
        '</RequestSystemStatus>'
    )

def xml_monitor_start_device(device_object: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<MonitorStart xmlns="{NS}" xmlns:xsi="{XSI}">'
        '<monitorObject>'
        f'<deviceObject xsi:type="Number">{device_object}</deviceObject>'
        '</monitorObject>'
        '<monitorType>device</monitorType>'
        '</MonitorStart>'
    )
