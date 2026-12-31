import os
import secrets
import sqlite3
import hashlib
import hmac
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, request, redirect, url_for, session, render_template_string, flash

# ---------------- Configuration ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "bridgesign.db")
KEY_FILE = os.path.join(BASE_DIR, ".secret_key")


def load_secret_key():
    """Use the environment variable, or create a private local key once."""
    key = os.environ.get("BRIDGESIGN_SECRET_KEY")
    if key:
        return key
    if not os.path.exists(KEY_FILE):
        with open(KEY_FILE, "w") as f:
            f.write(secrets.token_hex(32))
    with open(KEY_FILE) as f:
        return f.read().strip()


app = Flask(__name__)
app.secret_key = load_secret_key()
ADMIN_PASSWORD = os.environ.get("BRIDGESIGN_ADMIN_PASSWORD", "")


# ---------------- Database ----------------
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            display_name TEXT NOT NULL,
            phone_key TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS login_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            login_time TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id))""")


init_db()


# ---------------- Templates ----------------
def page(title, body):
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>""" + title + """</title>
<style>
:root { --bg:#f4f6fc; --panel:#fff; --text:#202944; --primary:#4355d8; --on:#fff; --border:#d5dbea; }
body.dark { --bg:#151a2b; --panel:#222a40; --text:#f4f6ff; --primary:#8794ff; --on:#000; --border:#3b4561; }
body.high-contrast { --bg:#000; --panel:#000; --text:#fff; --primary:#ff0; --on:#000; --border:#fff; }
body.large { font-size:19px; }
* { box-sizing:border-box; }
body { margin:0; padding:20px; font-family:Arial,sans-serif; background:var(--bg); color:var(--text); }
main { max-width:1100px; margin:auto; }
main.narrow { max-width:430px; }
h1, a { color:var(--primary); }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:18px; }
.panel { background:var(--panel); border:1px solid var(--border); border-radius:16px; padding:20px; margin-bottom:18px; min-width:0; overflow-x:auto; overflow-wrap:anywhere; }
input, select, textarea, button { font:inherit; border-radius:9px; padding:11px; }
input, select, textarea { width:100%; margin:6px 0 12px; border:1px solid var(--border); background:var(--panel); color:var(--text); }
textarea { min-height:100px; }
button { border:0; background:var(--primary); color:var(--on); font-weight:bold; cursor:pointer; margin:5px 4px 5px 0; }
button:disabled { opacity:.5; cursor:default; }
video { width:100%; min-height:220px; max-height:430px; background:#10131b; border-radius:12px; }
.result { border:1px solid var(--border); border-radius:10px; padding:12px; min-height:48px; }
table { border-collapse:collapse; width:100%; }
th, td { text-align:left; padding:9px; border-bottom:1px solid var(--border); }
</style>
</head>
<body>
""" + body + """
</body>
</html>"""


LOGIN_HTML = page("BridgeSign | Login", """
<main class="narrow"><div class="panel">
<h1>BridgeSign 🤝</h1>
<p>Helping deaf, non-speaking and hearing people communicate.</p>
{% for m in get_flashed_messages() %}<p><strong>{{ m }}</strong></p>{% endfor %}
<form method="POST">
  <label for="name">Your display name</label>
  <input id="name" name="name" maxlength="60" required>
  <label for="phone">10-digit phone number</label>
  <input id="phone" name="phone" inputmode="numeric" pattern="[0-9]{10}" maxlength="10" required>
  <button type="submit">Enter BridgeSign</button>
</form>
<p><small>Demo login only. It does not verify your identity or phone number.</small></p>
<a href="{{ url_for('admin_login') }}">Administrator login</a>
</div></main>
""")


HOME_HTML = page("BridgeSign Dashboard", """
<main>
<h1>BridgeSign 🤝</h1>
<p>Welcome, <strong>{{ name }}</strong> | <a href="{{ url_for('logout') }}">Log out</a></p>
<div class="grid">
  <section class="panel">
    <h2>🤟 Hand pose to text</h2>
    <p>Recognizes a few basic hand poses. It does not translate sign language.</p>
    <video id="camera" autoplay playsinline muted></video>
    <button id="startCamera">Start camera</button>
    <button id="stopCamera">Stop camera</button>
    <p id="cameraStatus" aria-live="polite">Camera is off.</p>
    <div class="result" id="gestureResult" aria-live="polite">Detected pose will appear here.</div>
    <button id="addGesture">Add pose to message</button>
  </section>
  <section class="panel">
    <h2>🎙️ Speech to text</h2>
    <p>Depends on your browser's speech recognition support.</p>
    <label for="speechLanguage">Spoken language</label>
    <select id="speechLanguage">
      <option value="en-IN">English (India)</option>
      <option value="hi-IN">Hindi</option>
      <option value="te-IN">Telugu</option>
      <option value="en-US">English (US)</option>
    </select>
    <button id="startSpeech">Start listening</button>
    <button id="stopSpeech">Stop listening</button>
    <div class="result" id="speechResult" aria-live="polite">Spoken words will appear here.</div>
    <button id="addSpeech">Add speech to message</button>
  </section>
</div>
<section class="panel">
  <h2>💬 Message</h2>
  <textarea id="message" maxlength="2000" aria-label="Message" placeholder="Type a message here..."></textarea>
  <button id="speakMessage">Read aloud</button>
  <button id="saveMessage">Save to history</button>
  <button id="clearMessage">Clear</button>
  <p id="messageStatus" aria-live="polite"></p>
</section>
<div class="grid">
  <section class="panel">
    <h2>🕘 History</h2>
    <p>Stored in this browser only.</p>
    <div id="history"></div>
    <button id="clearHistory">Clear history</button>
  </section>
  <section class="panel">
    <h2>♿ Accessibility</h2>
    <button data-mode="dark">Dark mode</button>
    <button data-mode="large">Large text</button>
    <button data-mode="high-contrast">High contrast</button>
  </section>
</div>
</main>
<script>
const $ = id => document.getElementById(id);
const camera = $("camera"), cameraStatus = $("cameraStatus"), message = $("message");
const gestureResult = $("gestureResult"), speechResult = $("speechResult");
const HISTORY_KEY = "bridgesign_history_{{ user_id }}";
let cameraStream = null, handLandmarker = null, cameraTimer = null, heardText = "";

function load(key) {
    try { return localStorage.getItem(key); } catch (e) { return null; }
}
function store(key, value) {
    try { localStorage.setItem(key, value); return true; } catch (e) { return false; }
}
function addText(text) {
    if (text) message.value = (message.value + " " + text).trim().slice(0, 2000);
}
function getHistory() {
    try { return JSON.parse(load(HISTORY_KEY) || "[]"); } catch (e) { return []; }
}
function renderHistory() {
    const items = getHistory().reverse();
    $("history").replaceChildren(...(items.length ? items : [{text: "No saved messages yet.", time: ""}]).map(item => {
        const p = document.createElement("p");
        p.textContent = (item.time ? item.time + ": " : "") + item.text;
        return p;
    }));
}

$("saveMessage").onclick = () => {
    const text = message.value.trim();
    if (!text) { $("messageStatus").textContent = "Enter a message first."; return; }
    const items = [...getHistory(), {text, time: new Date().toLocaleString()}].slice(-100);
    $("messageStatus").textContent = store(HISTORY_KEY, JSON.stringify(items))
        ? "Saved in this browser." : "Could not save history.";
    renderHistory();
};
$("clearHistory").onclick = () => {
    if (store(HISTORY_KEY, "[]")) renderHistory();
};
$("clearMessage").onclick = () => {
    message.value = "";
    $("messageStatus").textContent = "";
};
$("speakMessage").onclick = () => {
    const text = message.value.trim();
    if (!text || !("speechSynthesis" in window)) {
        $("messageStatus").textContent = text ? "Text-to-speech is not supported." : "Enter a message first.";
        return;
    }
    speechSynthesis.cancel();
    const speech = new SpeechSynthesisUtterance(text);
    speech.lang = $("speechLanguage").value;
    speechSynthesis.speak(speech);
};
$("addGesture").onclick = () => {
    if (gestureResult.textContent.endsWith("detected")) addText(gestureResult.textContent);
};
$("addSpeech").onclick = () => addText(heardText);

document.querySelectorAll("[data-mode]").forEach(button => {
    const mode = button.dataset.mode;
    if (load("bridgesign_" + mode) === "true") document.body.classList.add(mode);
    button.onclick = () => store("bridgesign_" + mode, document.body.classList.toggle(mode));
});
renderHistory();

// Speech recognition
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition) {
    const recognizer = new SpeechRecognition();
    recognizer.continuous = true;
    recognizer.interimResults = true;
    recognizer.onresult = event => {
        heardText = Array.from(event.results, r => r[0].transcript).join(" ").trim();
        speechResult.textContent = heardText;
    };
    recognizer.onerror = event => speechResult.textContent = "Speech error: " + event.error;
    recognizer.onend = () => $("startSpeech").disabled = false;
    $("startSpeech").onclick = () => {
        recognizer.lang = $("speechLanguage").value;
        try {
            recognizer.start();
            heardText = "";
            $("startSpeech").disabled = true;
            speechResult.textContent = "Listening...";
        } catch (e) {
            speechResult.textContent = "Please wait a moment and try again.";
        }
    };
    $("stopSpeech").onclick = () => recognizer.stop();
} else {
    speechResult.textContent = "Speech recognition is not supported in this browser.";
    $("startSpeech").disabled = $("stopSpeech").disabled = true;
}

// Hand pose detection with MediaPipe
async function loadHandModel() {
    const base = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14";
    const vision = await import(base);
    const files = await vision.FilesetResolver.forVisionTasks(base + "/wasm");
    handLandmarker = await vision.HandLandmarker.createFromOptions(files, {
        baseOptions: {
            modelAssetPath: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
        },
        runningMode: "VIDEO",
        numHands: 1
    });
}

function detectPose(points) {
    const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
    const extended = [8, 12, 16, 20].filter(tip =>
        distance(points[tip], points[0]) > distance(points[tip - 2], points[0]) * 1.12).length;
    if (extended === 4) return "Open hand detected";
    if (extended === 0) return "Closed hand detected";
    if (extended === 1) return "One-finger pose detected";
    return "Partially open hand detected";
}

function detectFrame() {
    if (!cameraStream || !handLandmarker || camera.readyState < 2) return;
    try {
        const hands = handLandmarker.detectForVideo(camera, performance.now()).landmarks;
        gestureResult.textContent = hands.length ? detectPose(hands[0]) : "No hand found.";
    } catch (e) {
        cameraStatus.textContent = "Could not process the camera frame.";
    }
}

function stopCamera() {
    clearInterval(cameraTimer);
    if (cameraStream) cameraStream.getTracks().forEach(track => track.stop());
    cameraStream = null;
    camera.srcObject = null;
    $("startCamera").disabled = false;
    cameraStatus.textContent = "Camera is off.";
}

$("startCamera").onclick = async () => {
    $("startCamera").disabled = true;
    try {
        cameraStatus.textContent = "Starting camera...";
        cameraStream = await navigator.mediaDevices.getUserMedia({video: {facingMode: "user"}});
        camera.srcObject = cameraStream;
        await camera.play();
        if (!handLandmarker) {
            cameraStatus.textContent = "Loading hand model...";
            await loadHandModel();
        }
        if (!cameraStream) return;  // stopped while loading
        cameraStatus.textContent = "Camera running. Show one hand.";
        clearInterval(cameraTimer);
        cameraTimer = setInterval(detectFrame, 250);
    } catch (e) {
        stopCamera();
        cameraStatus.textContent = "Camera/model error: " + e.message;
    }
};
$("stopCamera").onclick = stopCamera;
</script>
""")


ADMIN_LOGIN_HTML = page("BridgeSign Admin Login", """
<main class="narrow"><div class="panel">
<h1>BridgeSign Admin</h1>
{% for m in get_flashed_messages() %}<p><strong>{{ m }}</strong></p>{% endfor %}
{% if configured %}
<form method="POST">
  <label for="password">Administrator password</label>
  <input id="password" type="password" name="password" required>
  <button type="submit">Log in</button>
</form>
{% else %}
<p>Set BRIDGESIGN_ADMIN_PASSWORD before starting the app.</p>
{% endif %}
<a href="{{ url_for('index') }}">Back to BridgeSign</a>
</div></main>
""")


ADMIN_HTML = page("BridgeSign Admin Dashboard", """
<main>
<h1>Admin Dashboard</h1>
<p><a href="{{ url_for('admin_logout') }}">Admin logout</a> | <a href="{{ url_for('index') }}">Back to app</a></p>
<section class="panel"><p>Total users: <strong>{{ total_users }}</strong> | Total logins: <strong>{{ total_logins }}</strong></p></section>
<section class="panel">
<h2>Users</h2>
<table><tr><th>ID</th><th>Name</th><th>Registered (UTC)</th></tr>
{% for u in users %}<tr><td>{{ u.id }}</td><td>{{ u.display_name }}</td><td>{{ u.created_at }}</td></tr>
{% else %}<tr><td colspan="3">No users yet.</td></tr>{% endfor %}
</table>
</section>
<section class="panel">
<h2>Recent logins</h2>
<table><tr><th>ID</th><th>User</th><th>Time (UTC)</th><th>Status</th></tr>
{% for l in logins %}<tr><td>{{ l.id }}</td><td>{{ l.display_name }}</td><td>{{ l.login_time }}</td><td>{{ l.status }}</td></tr>
{% else %}<tr><td colspan="4">No logins yet.</td></tr>{% endfor %}
</table>
</section>
</main>
""")


# ---------------- User routes ----------------
@app.route("/", methods=["GET", "POST"])
def index():
    if session.get("user_id"):
        return redirect(url_for("home"))
    if request.method != "POST":
        return render_template_string(LOGIN_HTML)

    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    if not name or len(name) > 60:
        flash("Enter a name between 1 and 60 characters.")
        return redirect(url_for("index"))
    if len(phone) != 10 or not (phone.isascii() and phone.isdigit()):
        flash("Enter a valid 10-digit phone number.")
        return redirect(url_for("index"))

    # Keyed hash: the raw phone number is never stored.
    phone_key = hmac.new(app.secret_key.encode(), phone.encode(), hashlib.sha256).hexdigest()
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with get_db() as conn:
        user = conn.execute("SELECT id FROM users WHERE phone_key = ?", (phone_key,)).fetchone()
        if user is None:
            user_id = conn.execute(
                "INSERT INTO users (display_name, phone_key, created_at) VALUES (?, ?, ?)",
                (name, phone_key, timestamp)).lastrowid
        else:
            user_id = user["id"]
            conn.execute("UPDATE users SET display_name = ? WHERE id = ?", (name, user_id))
        conn.execute(
            "INSERT INTO login_history (user_id, login_time, status) VALUES (?, ?, ?)",
            (user_id, timestamp, "success"))

    session.clear()
    session["user_id"] = user_id
    session["name"] = name
    return redirect(url_for("home"))


@app.route("/home")
def home():
    if not session.get("user_id"):
        return redirect(url_for("index"))
    return render_template_string(HOME_HTML, name=session.get("name", "User"), user_id=session["user_id"])


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ---------------- Admin routes ----------------
def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST" and ADMIN_PASSWORD:
        supplied = request.form.get("password", "")
        if hmac.compare_digest(supplied.encode(), ADMIN_PASSWORD.encode()):
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Incorrect administrator password.")
    return render_template_string(ADMIN_LOGIN_HTML, configured=bool(ADMIN_PASSWORD))


@app.route("/admin")
@admin_required
def admin_dashboard():
    with get_db() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_logins = conn.execute("SELECT COUNT(*) FROM login_history").fetchone()[0]
        users = conn.execute("SELECT id, display_name, created_at FROM users ORDER BY id DESC").fetchall()
        logins = conn.execute(
            """SELECT login_history.id, users.display_name, login_history.login_time, login_history.status
               FROM login_history JOIN users ON users.id = login_history.user_id
               ORDER BY login_history.id DESC LIMIT 100""").fetchall()
    return render_template_string(ADMIN_HTML, total_users=total_users, total_logins=total_logins,
                                  users=users, logins=logins)


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin_login"))


if __name__ == "__main__":
    print("Open http://127.0.0.1:5000 in your browser.")
    app.run(host="127.0.0.1", port=5000, debug=False)
