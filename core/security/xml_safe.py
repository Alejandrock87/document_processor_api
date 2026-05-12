from defusedxml import ElementTree as SafeET


def parse_xml_bytes(data: bytes):
    return SafeET.fromstring(data)
