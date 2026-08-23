"""Wire protocol shared by the server and every device agent.

Everything travels over a single WebSocket as newline-free JSON objects.
Each message has a "type" field; the rest depends on that type.

Agent -> Server
    hello    {type, device_id, token, name, platform, skills:[ToolSpec]}
    result   {type, req_id, ok, output|error}
    event    {type, name, data}            # unsolicited (battery low, sms arrived)
    pong     {type}

Server -> Agent
    hello_ok {type, server_name}
    invoke   {type, req_id, skill, args}
    ping     {type}
    error    {type, message}

A ToolSpec is what an agent advertises at hello time. The server collects
specs from every connected device and hands them to the brain, so adding a
new device never requires touching the brain.

    {
      "name": "play_music",
      "description": "Play a song or resume playback",
      "args": {"query": "song or artist name, optional"},
      "dangerous": false,
      "timeout": 0          # seconds; 0 means the server's default
    }
"""

PROTOCOL_VERSION = 1

# agent -> server
HELLO = "hello"
RESULT = "result"
EVENT = "event"
PONG = "pong"

# server -> agent
HELLO_OK = "hello_ok"
INVOKE = "invoke"
PING = "ping"
ERROR = "error"


def tool_spec(name, description, args=None, dangerous=False, timeout=0):
    """Build a ToolSpec. `args` maps arg name -> human description.

    `timeout` is for the handful of skills that legitimately run for minutes
    rather than seconds -- a twenty-step mission, or indexing a folder. The
    server's default is tuned for a skill that reads a battery, and applying it
    to those would kill every one of them just as it got going.
    """
    spec = {
        "name": name,
        "description": description,
        "args": args or {},
        "dangerous": dangerous,
    }
    if timeout:
        spec["timeout"] = float(timeout)
    return spec
