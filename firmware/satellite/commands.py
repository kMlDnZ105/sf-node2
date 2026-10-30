import protocol

_reset_requested = False
_mode = protocol.MODE_NOMINAL


def set_mode(mode):
    global _mode
    if mode in (protocol.MODE_SAFE, protocol.MODE_NOMINAL):
        _mode = mode
        return True
    return False


def mode():
    return _mode


def reset_requested():
    return _reset_requested


def handle(payload):
    global _reset_requested
    if not payload:
        return protocol.pack(protocol.TYPE_NACK, b"\x00"), False
    cmd = payload[0]
    args = payload[1:]
    if cmd == protocol.CMD_PING:
        return protocol.pack(protocol.TYPE_ACK, bytes([cmd])), False
    if cmd == protocol.CMD_GET_TLM:
        return protocol.pack(protocol.TYPE_ACK, bytes([cmd])), True
    if cmd == protocol.CMD_SET_MODE:
        if not args:
            return protocol.pack(protocol.TYPE_NACK, bytes([cmd])), False
        ok = set_mode(args[0])
        kind = protocol.TYPE_ACK if ok else protocol.TYPE_NACK
        return protocol.pack(kind, bytes([cmd, _mode])), False
    if cmd == protocol.CMD_RESET:
        _reset_requested = True
        return protocol.pack(protocol.TYPE_ACK, bytes([cmd])), False
    return protocol.pack(protocol.TYPE_NACK, bytes([cmd])), False
