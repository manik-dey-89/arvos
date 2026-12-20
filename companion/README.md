# ARVOS Companion Agent

The ARVOS Companion Agent runs locally on your Windows PC and lets the ARVOS deployed website launch applications on your device over a secure, authenticated WebSocket connection.

---

## Prerequisites

- **Python 3.9 or later** — [python.org/downloads](https://www.python.org/downloads/)
- **Windows 10 or 11**

---

## Installation

```bash
cd companion
pip install -r requirements.txt
```

---

## Get Your Pairing Token

1. Log into the ARVOS site at [https://arvos-backend.onrender.com](https://arvos-backend.onrender.com) (or your deployed frontend URL).
2. Open the **App Launcher** panel.
3. Click **"Connect Your Device"**.
4. Copy the pairing token shown in the command.

---

## Run the Agent

```bash
python agent.py --token <your-token> --server wss://arvos-backend.onrender.com
```

Replace `<your-token>` with the token you copied above.

---

## Expected Output on Successful Connection

```
[ARVOS Agent] Connecting to wss://arvos-backend.onrender.com/ws/agent …
[ARVOS Agent] Connected. Authenticating…
[ARVOS Agent] Authenticated as user: <your-user-id>
[ARVOS Agent] Received command: list_apps
[ARVOS Agent] Sent 142 apps.
```

After seeing "Authenticated", go back to the ARVOS website, click **Check Connection**, and your installed apps will appear in the launcher.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `Authentication failed: Invalid token` | Wrong or expired token | Re-copy the token from the ARVOS site |
| `ModuleNotFoundError: No module named 'websockets'` | Package not installed | Run `pip install websockets>=11.0` |
| Connection refused / timeout | Firewall or VPN blocking outbound WSS | Allow outbound TCP port 443 to `arvos-backend.onrender.com` |
| `python` not found | Python not on PATH | Re-install Python and check "Add to PATH" |
| `winreg` import error | Running on non-Windows OS | The agent requires Windows; Linux/macOS are not supported |

---

## Security

- The agent **only launches apps from your installed app list** — it never executes arbitrary shell commands.
- The app list (allowlist) is rebuilt every time the website requests it; only paths in that list can be launched.
- Communication is encrypted via TLS (WSS).
- Each user's pairing token is unique and derived from their account; one user's commands can never reach another user's device.
- The agent never exposes a local HTTP port and never accepts commands from anyone except the authenticated ARVOS backend.
