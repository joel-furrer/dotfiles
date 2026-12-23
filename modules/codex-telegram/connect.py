"""Forward a single HTTPS CONNECT request to the corresponding fixed TLS socket."""

import os
import sys


def main():
    request = sys.stdin.buffer.raw.readline(1024)
    routes = {
        b"chatgpt.com:443": "/transport/chat.sock",
        b"auth.openai.com:443": "/transport/login.sock",
    }
    fields = request.split()
    if len(fields) != 3 or fields[0] != b"CONNECT" or fields[1] not in routes:
        sys.stdout.buffer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
        return
    remaining = 8192
    while remaining:
        line = sys.stdin.buffer.raw.readline(remaining)
        if line == b"\r\n":
            sys.stdout.buffer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            sys.stdout.buffer.flush()
            os.execlp("socat", "socat", "STDIO", "UNIX-CONNECT:" + routes[fields[1]])
        if not line:
            return
        remaining -= len(line)


if __name__ == "__main__":
    main()
