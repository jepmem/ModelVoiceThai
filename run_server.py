"""Start the local studio, reuse a running instance, and open it once ready."""
import argparse
import json
import socket
import threading
import urllib.error
import urllib.request
import webbrowser

HOST = '127.0.0.1'
PORT = 7860
URL = f'http://{HOST}:{PORT}'
APP_ID = 'kickl-local-voice'


def server_is_ready():
    try:
        # This readiness probe always stays on loopback, even with system proxies.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(URL + '/api/health', timeout=.8) as response:
            body = json.load(response)
            return isinstance(body, dict) and body.get('app') == APP_ID and body.get('status') == 'ok'
    except (OSError, ValueError, urllib.error.URLError):
        return False


def port_is_in_use():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(.5)
        return probe.connect_ex((HOST, PORT)) == 0


def open_when_ready(stopped):
    for _ in range(120):
        if stopped.is_set():
            return
        if server_is_ready():
            webbrowser.open(URL)
            return
        if stopped.wait(.5):
            return


def launch(open_browser=True):
    if server_is_ready():
        print(f'KICKL Local Voice is already running: {URL}', flush=True)
        if open_browser:
            webbrowser.open(URL)
        return 0
    if port_is_in_use():
        print(f'Port {PORT} is occupied by another server. Close that server and run start.bat again.', flush=True)
        return 1
    print(f'KICKL Local Voice: {URL}', flush=True)
    print('Keep this window open while using the website. Press Ctrl+C to stop.', flush=True)
    stopped = threading.Event()
    if open_browser:
        threading.Thread(target=open_when_ready, args=(stopped,), daemon=True).start()
    try:
        import uvicorn
        uvicorn.run('app:app', host=HOST, port=PORT, access_log=False)
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    raise SystemExit(launch(open_browser=not args.no_browser))
