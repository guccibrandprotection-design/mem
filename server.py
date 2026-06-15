import http.server
import socketserver
import json
import os
import base64
import re

PORT = 8000
DB_FILE = 'database.json'
UPLOAD_DIR = 'uploads'

os.makedirs(UPLOAD_DIR, exist_ok=True)


def save_base64_image(base64_data, asset_id, suffix='thumb'):
    """Extract base64 image data, save to file, return /uploads/filename URL"""
    try:
        match = re.match(r'data:(image/\w+);base64,(.+)', base64_data, re.DOTALL)
        if not match:
            return base64_data  # Not base64, return as-is

        mime_type = match.group(1)
        raw_b64 = match.group(2)

        ext = 'jpg'
        if 'png' in mime_type:
            ext = 'png'
        elif 'webp' in mime_type:
            ext = 'webp'

        filename = f"{asset_id}-{suffix}.{ext}"
        filepath = os.path.join(UPLOAD_DIR, filename)

        with open(filepath, 'wb') as f:
            f.write(base64.b64decode(raw_b64))

        print(f"  Saved image: {filepath}")
        return f'/uploads/{filename}'
    except Exception as e:
        print(f"  Error saving image: {e}")
        return base64_data


class SuterStockHandler(http.server.SimpleHTTPRequestHandler):

    def _send_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(200)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        # --- API: List all assets ---
        if self.path == '/api/assets':
            assets = {}
            if os.path.exists(DB_FILE):
                try:
                    with open(DB_FILE, 'r', encoding='utf-8') as f:
                        assets = json.load(f)
                except Exception as e:
                    print(f"DB read error: {e}")

            data = json.dumps(assets, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(data)
            return

        # --- Static: Serve uploaded image files ---
        if self.path.startswith('/uploads/'):
            # Strip leading slash to get relative path
            filepath = self.path[1:]  # removes leading /
            if os.path.isfile(filepath):
                ext = os.path.splitext(filepath)[1].lower()
                ctype = {
                    '.jpg': 'image/jpeg',
                    '.jpeg': 'image/jpeg',
                    '.png': 'image/png',
                    '.webp': 'image/webp',
                    '.gif': 'image/gif',
                }.get(ext, 'application/octet-stream')

                with open(filepath, 'rb') as f:
                    data = f.read()

                self.send_response(200)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'public, max-age=86400')
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b'Not found')
            return

        # --- All other files: serve normally (HTML, CSS, JS, etc.) ---
        super().do_GET()

    def do_POST(self):
        if self.path == '/api/assets':
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length)

            try:
                payload = json.loads(body.decode('utf-8'))
                action = payload.get('action', 'save')

                # Load current DB
                assets = {}
                if os.path.exists(DB_FILE):
                    try:
                        with open(DB_FILE, 'r', encoding='utf-8') as f:
                            assets = json.load(f)
                    except:
                        pass

                if action == 'delete':
                    aid = payload.get('id')
                    if aid in assets:
                        del assets[aid]
                        with open(DB_FILE, 'w', encoding='utf-8') as f:
                            json.dump(assets, f, ensure_ascii=False, indent=2)
                    resp = json.dumps({'status': 'success'}).encode('utf-8')

                else:
                    asset = payload.get('asset', {})
                    aid = asset.get('id', '')
                    print(f"[POST] Saving asset: {aid} - {asset.get('title')}")

                    # Convert base64 thumbnail → real file
                    thumb = asset.get('thumbnail', '')
                    if thumb.startswith('data:'):
                        asset['thumbnail'] = save_base64_image(thumb, aid, 'thumb')

                    # Convert base64 sub-images → real files
                    new_subs = []
                    for i, img in enumerate(asset.get('subImages', [])):
                        if img.startswith('data:'):
                            new_subs.append(save_base64_image(img, aid, f'sub{i}'))
                        else:
                            new_subs.append(img)
                    asset['subImages'] = new_subs

                    # Don't store large base64 original in DB
                    asset.pop('originalMediaUrl', None)
                    asset.pop('originalSubImages', None)
                    if asset.get('originalMediaUrl', '').startswith('data:'):
                        asset['originalMediaUrl'] = asset.get('thumbnail', '')

                    assets[aid] = asset
                    with open(DB_FILE, 'w', encoding='utf-8') as f:
                        json.dump(assets, f, ensure_ascii=False, indent=2)

                    print(f"  Saved! Thumbnail: {asset.get('thumbnail', '')[:60]}")
                    resp = json.dumps({
                        'status': 'success',
                        'id': aid,
                        'thumbnail': asset.get('thumbnail', '')
                    }).encode('utf-8')

                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(resp)))
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(resp)

            except Exception as e:
                import traceback
                traceback.print_exc()
                err = json.dumps({'status': 'error', 'message': str(e)}).encode('utf-8')
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(err)))
                self.end_headers()
                self.wfile.write(err)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        print(f"[{self.address_string()}] {format % args}")


if __name__ == '__main__':
    # Change to script directory so static files resolve correctly
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(('', PORT), SuterStockHandler) as httpd:
        import socket
        # Get local IP for mobile access info
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('8.8.8.8', 80))
            local_ip = s.getsockname()[0]
            s.close()
        except:
            local_ip = 'YOUR_IP'

        print('=' * 45)
        print(f'  Suter-Stock Server')
        print(f'  PC:     http://localhost:{PORT}')
        print(f'  Mobile: http://{local_ip}:{PORT}')
        print(f'  DB:     {os.path.abspath(DB_FILE)}')
        print(f'  Images: {os.path.abspath(UPLOAD_DIR)}/')
        print('=' * 45)
        print('Press Ctrl+C to stop\n')

        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print('\nServer stopped.')
