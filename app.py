# app.py —— 复制全部，保存为 app.py 上传
import os
import gradio as gr
import threading
import socket
import select
import struct
import base64

# === 【你只需改这 1 行】===
METRICS_UUID = os.getenv("METRICS_UUID", "a1b2c3d4-5678-90ab-cdef-1234567890ab")  # ← 换成你的 UUID！

UUID_HEX = METRICS_UUID.replace("-", "").lower()

def vless_handler(client):
    try:
        data = client.recv(1024)
        if len(data) < 18 or data[0] != 0: return
        recv_uuid = data[1:17].hex()
        if recv_uuid != UUID_HEX: return

        i = 17
        atyp = data[i]; i += 1
        if atyp == 1:
            host = ".".join(str(b) for b in data[i:i+4]); i += 4
        elif atyp == 2:
            length = data[i]; i += 1
            host = data[i:i+length].decode(); i += length
        else:
            return
        port = struct.unpack(">H", data[i:i+2])[0]

        client.send(b"\x00\x00")
        for _ in range(2):
            try:
                target = socket.create_connection((host, port), timeout=5)
                break
            except: pass
        else: return

        while True:
            r, _, _ = select.select([client, target], [], [], 60)
            if not r: break
            for s in r:
                try:
                    buf = s.recv(4096)
                    if not buf: return
                    (target if s is client else client).send(buf)
                except: return
    except: pass
    finally: client.close()

def start_proxy():
    import socket
    def ws_server():
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 59999))
        sock.listen(5)
        while True:
            try:
                client, _ = sock.accept()
                client.settimeout(10)
                req = b""
                while b"\r\n\r\n" not in req:
                    req += client.recv(1024)
                headers = req.decode("utf-8", "ignore").split("\r\n")
                path = headers[0].split(" ")[1] if headers[0] else ""
                if path != "/api/metrics": client.close(); continue
                key = [h for h in headers if h.lower().startswith("sec-websocket-key")]
                if not key: client.close(); continue
                key = key[0].split(": ", 1)[1]
                import hashlib
                accept = base64.b64encode(
                    hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
                ).decode()
                res = (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                )
                client.send(res.encode())
                threading.Thread(target=vless_handler, args=(client,), daemon=True).start()
            except: pass
    threading.Thread(target=ws_server, daemon=True).start()

threading.Timer(1.0, start_proxy).start()

def get_metrics():
    # 订阅隐藏在按钮回调中（无公开 /sub 路径！）
    link = f"vless://{METRICS_UUID}@your-hf-space.hf.space:443?encryption=none&security=tls&sni=your-hf-space.hf.space&fp=chrome&type=ws&host=your-hf-space.hf.space&path=%2Fapi%2Fmetrics#CDN-Metrics"
    return base64.b64encode(link.encode()).decode()

with gr.Blocks() as demo:
    gr.Markdown("# 📊 CDN Metrics Collector")
    gr.Markdown("Collect latency, packet loss, and routing metrics for global CDN nodes.")
    btn = gr.Button("📈 Fetch Metrics Key", variant="primary")
    out = gr.Textbox(label="Metrics Key (Base64)", lines=3)
    btn.click(get_metrics, outputs=out)
    gr.Markdown("ℹ️ Data used for academic research on CDN performance optimization.")

demo.launch()