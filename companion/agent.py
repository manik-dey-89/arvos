"""
ARVOS Companion Agent
Requirements: websockets>=11.0 (standard library otherwise: asyncio, winreg, os, subprocess, json, hashlib, platform, argparse)
Run: python agent.py --token <your-token> --server wss://arvos-backend.onrender.com
"""

import asyncio
import os
import subprocess
import json
import platform
import argparse
import sys

try:
    import websockets
except ImportError:
    print("[ERROR] 'websockets' package is not installed. Run: pip install websockets>=11.0")
    sys.exit(1)

# ─── App scanning ──────────────────────────────────────────────────────────────

def _scan_start_menu_lnks() -> list[dict]:
    """Scan Start Menu folders for .lnk shortcut files."""
    apps = []
    dirs = []
    appdata = os.environ.get("APPDATA", "")
    programdata = os.environ.get("ProgramData", "")
    if appdata:
        dirs.append(os.path.join(appdata, "Microsoft", "Windows", "Start Menu"))
    if programdata:
        dirs.append(os.path.join(programdata, "Microsoft", "Windows", "Start Menu"))

    for base in dirs:
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for fname in files:
                if fname.lower().endswith(".lnk"):
                    full = os.path.join(root, fname)
                    name = fname[:-4]  # strip .lnk
                    apps.append({"name": name, "path": full, "icon": ""})
    return apps


def _scan_registry_uninstall() -> list[dict]:
    """Scan HKLM and HKCU Uninstall registry keys for installed apps."""
    apps = []
    if platform.system() != "Windows":
        return apps
    try:
        import winreg
    except ImportError:
        return apps

    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, subkey in keys:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                count = winreg.QueryInfoKey(key)[0]
                for i in range(count):
                    try:
                        sub_name = winreg.EnumKey(key, i)
                        with winreg.OpenKey(key, sub_name) as sub:
                            def _val(name):
                                try:
                                    return winreg.QueryValueEx(sub, name)[0]
                                except OSError:
                                    return ""

                            display_name = _val("DisplayName")
                            install_loc  = _val("InstallLocation")
                            display_icon = _val("DisplayIcon")

                            if not display_name:
                                continue

                            # Determine a usable path
                            path = ""
                            if display_icon:
                                # DisplayIcon may be "C:\path\app.exe,0" — strip the index
                                icon_path = display_icon.split(",")[0].strip().strip('"')
                                if icon_path.lower().endswith(".exe") and os.path.isfile(icon_path):
                                    path = icon_path

                            if not path and install_loc and os.path.isdir(install_loc):
                                # Walk install dir for a matching exe
                                for f in os.listdir(install_loc):
                                    if f.lower().endswith(".exe"):
                                        candidate = os.path.join(install_loc, f)
                                        if os.path.isfile(candidate):
                                            path = candidate
                                            break

                            if path:
                                apps.append({"name": display_name, "path": path, "icon": ""})
                    except OSError:
                        continue
        except OSError:
            continue
    return apps


def scan_installed_apps() -> list[dict]:
    """Return a deduplicated list of installed apps from Start Menu and registry."""
    seen_paths: set[str] = set()
    result = []

    for app in _scan_start_menu_lnks() + _scan_registry_uninstall():
        norm = os.path.normcase(app["path"])
        if norm not in seen_paths:
            seen_paths.add(norm)
            result.append(app)

    result.sort(key=lambda a: a["name"].lower())
    return result


# ─── Launch ────────────────────────────────────────────────────────────────────

def launch_app(path: str) -> tuple[bool, str]:
    """Launch an app by path. Returns (success, error_message)."""
    try:
        os.startfile(path)
        return True, ""
    except AttributeError:
        # os.startfile not available (non-Windows)
        pass
    except Exception as e:
        # startfile failed; try Popen as fallback
        try:
            subprocess.Popen([path])
            return True, ""
        except Exception as e2:
            return False, str(e2)
    try:
        subprocess.Popen([path])
        return True, ""
    except Exception as e:
        return False, str(e)


# ─── WebSocket agent ──────────────────────────────────────────────────────────

async def run_agent(token: str, server_url: str):
    _allowlist: set[str] = set()
    delay = 1

    while True:
        print(f"[ARVOS Agent] Connecting to {server_url} …")
        try:
            async with websockets.connect(server_url) as ws:
                print("[ARVOS Agent] Connected. Authenticating…")
                delay = 1  # reset backoff on successful connection

                # Step 1: authenticate
                await ws.send(json.dumps({"type": "auth", "token": token}))

                raw = await asyncio.wait_for(ws.recv(), timeout=15)
                msg = json.loads(raw)

                if msg.get("type") == "auth_ok":
                    print(f"[ARVOS Agent] Authenticated as user: {msg.get('user_id')}")
                elif msg.get("type") == "auth_fail":
                    print(f"[ARVOS Agent] Authentication failed: {msg.get('error', 'Invalid token')}")
                    print("[ARVOS Agent] Exiting — check your token.")
                    return
                else:
                    print(f"[ARVOS Agent] Unexpected response: {msg}")
                    return

                # Step 2: receive loop
                while True:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=70)
                    except asyncio.TimeoutError:
                        # Send a keepalive ping and continue
                        await ws.send(json.dumps({"type": "pong"}))
                        continue

                    try:
                        msg = json.loads(raw)
                    except json.JSONDecodeError:
                        print("[ARVOS Agent] Received non-JSON message, skipping.")
                        continue

                    mtype = msg.get("type")
                    print(f"[ARVOS Agent] Received command: {mtype}")

                    if mtype == "list_apps":
                        apps = scan_installed_apps()
                        # Update allowlist
                        _allowlist.clear()
                        for a in apps:
                            _allowlist.add(os.path.normcase(a["path"]))
                        await ws.send(json.dumps({"type": "apps", "apps": apps}))
                        print(f"[ARVOS Agent] Sent {len(apps)} apps.")

                    elif mtype == "launch":
                        req_id = msg.get("id", "")
                        path   = msg.get("path", "")
                        norm   = os.path.normcase(path)
                        if norm not in _allowlist:
                            await ws.send(json.dumps({
                                "type":    "launch_result",
                                "id":      req_id,
                                "success": False,
                                "error":   "Not in allowlist",
                            }))
                        else:
                            ok, err = launch_app(path)
                            await ws.send(json.dumps({
                                "type":    "launch_result",
                                "id":      req_id,
                                "success": ok,
                                "error":   err,
                            }))
                            if ok:
                                print(f"[ARVOS Agent] Launched: {path}")
                            else:
                                print(f"[ARVOS Agent] Launch failed: {err}")

                    elif mtype == "ping":
                        await ws.send(json.dumps({"type": "pong"}))

                    else:
                        print(f"[ARVOS Agent] Unknown command type: {mtype!r}")

        except (websockets.exceptions.ConnectionClosed,
                websockets.exceptions.ConnectionClosedError,
                websockets.exceptions.ConnectionClosedOK,
                OSError) as e:
            print(f"[ARVOS Agent] Disconnected: {e}")
        except asyncio.TimeoutError:
            print("[ARVOS Agent] Connection timed out.")
        except Exception as e:
            print(f"[ARVOS Agent] Error: {e}")

        print(f"[ARVOS Agent] Reconnecting in {delay}s…")
        await asyncio.sleep(delay)
        delay = min(delay * 2, 30)


def main():
    parser = argparse.ArgumentParser(description="ARVOS Companion Agent")
    parser.add_argument("--token",  required=True, help="Pairing token from ARVOS website")
    parser.add_argument("--server", required=True, help="WebSocket server URL, e.g. wss://arvos-backend.onrender.com")
    args = parser.parse_args()

    # Normalise server URL: append /ws/agent if not already present
    server = args.server.rstrip("/")
    if not server.endswith("/ws/agent"):
        server = server + "/ws/agent"

    asyncio.run(run_agent(args.token, server))


if __name__ == "__main__":
    main()
