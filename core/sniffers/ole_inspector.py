def is_ole_signature(content: bytes) -> bool:
    # OLE Compound File signature: D0 CF 11 E0 A1 B1 1A E1
    return content.startswith(bytes.fromhex("D0CF11E0A1B11AE1"))
