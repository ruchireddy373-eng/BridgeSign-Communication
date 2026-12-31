
import os
import sqlite3
import hashlib
import hmac
from datetime import datetime, timezone
from functools import wraps

from flask import (
    Flask, request, redirect, url_for, session,
    render_template_string, flash
)

# --------------------------------------------------
# 1. APP CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)
app.secret_key = os.environ.get(
    "BRIDGESIGN_SECRET_KEY",
    "bridgesign-local-demo-key-change-before-deployment"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "bridgesign.db")

ADMIN_PASSWORD = os.environ.get("BRIDGESIGN_ADMIN_PASSWORD", "")


# --------------------------------------------------
# 2. DATABASE
# --------------------------------------------------

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display_name TEXT NOT NULL,
                phone_key TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS login_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                login_time TEXT NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)


init_db()


# --------------------------------------------------
# 3. HTML: LOGIN PAGE
# --------------------------------------------------

LOGIN_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BridgeSign | Login</title>
<style>
* { box-sizing: border-box; }
body {
    margin: 0; font-family: Arial, sans-serif;
    background: linear-gradient(135deg, #e7edff, #f8faff);
    color: #18213b; min-height: 100vh;
    display: grid; place-items: center; padding: 20px;
}
.card {
    background: white; padding: 32px; border-radius: 20px;
    width: 100%; max-width: 430px;
    box-shadow: 0 12px 40px #1d32651a;
}
h1 { margin-bottom: 8px; color: #3549c9; }
p { line-height: 1.5; color: #536078; }
label { display: block; margin-top: 18px; font-weight: bold; }
input {
    width: 100%; padding: 13px; margin-top: 8px;
    border: 1px solid #cbd3e5; border-radius: 10px;
    font-size: 16px;
}
button, .link {
    display: block; width: 100%; margin-top: 20px;
    padding: 13px; border: 0; border-radius: 10px;
    background: #4355d8; color: white; font-size: 16px;
    font-weight: bold; text-align: center; cursor: pointer;
    text-decoration: none;
}
.notice {
    padding: 10px; background: #fff4d8;
    border-radius: 8px; color: #765313;
}
.error { color: #b42318; }
</style>
</head>
<body>
<div class="card">
    <h1>BridgeSign 🤝</h1>
    <p>Communication made easier for sign-language users and everyone around them.</p>

    {% for message in get_flashed_messages() %}
        <p class="notice">{{ message }}</p>
    {% endfor %}

    <form method="POST">
        <label for="name">Your display name</label>
        <input id="name" name="name" maxlength="60"
               placeholder="Enter your name" required>

        <label for="phone">10-digit phone number</label>
        <input id="phone" name="phone" inputmode="numeric"
               pattern="[0-9]{10}" maxlength="10"
               placeholder="Enter 10 digits" required>

        <button type="submit">Enter BridgeSign</button>
    </form>

    <p><small>Demo login only: this form does not verify your identity or phone ownership.</small></p>
    <a class="link" href="{{ url_for('admin_login') }}">Administrator login</a>
</div>
</body>
</html>
"""


# --------------------------------------------------
# 4. HTML: MAIN BRIDGESIGN DASHBOARD
# --------------------------------------------------

HOME_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BridgeSign Dashboard</title>
<style>
:root {
    --bg: #f4f6fc; --panel: #fff; --text: #202944;
    --muted: #68738b; --primary: #4355d8; --border: #e1e6f1;
}
body {
    margin: 0; font-family: Arial, sans-serif;
    background: var(--bg); color: var(--text);
    font-size: 16px; transition: background .2s, color .2s;
}
body.dark {
    --bg: #151a2b; --panel: #222a40; --text: #f4f6ff;
    --muted: #c0c8db; --primary: #8794ff; --border: #3b4561;
}
body.large { font-size: 19px; }
body.high-contrast {
    --bg: #000; --panel: #000; --text: #fff;
    --muted: #fff; --primary: #ff0; --border: #fff;
}
* { box-sizing: border-box; }
header {
    background: var(--panel); border-bottom: 1px solid var(--border);
    padding: 16px 5%; display: flex; justify-content: space-between;
    align-items: center; gap: 15px; flex-wrap: wrap;
}
header h1 { margin: 0; color: var(--primary); }
header a { color: var(--primary); font-weight: bold; }
main { max-width: 1200px; margin: auto; padding: 24px 18px; }
.welcome { margin-bottom: 22px; }
.welcome p { color: var(--muted); }
.grid {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
}
.panel {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 16px; padding: 20px; min-width: 0;
}
.panel h2 { margin-top: 0; }
.full { grid-column: 1 / -1; }
button, select, textarea, input {
    font: inherit; border-radius: 9px; padding: 11px;
}
button {
    border: 0; background: var(--primary); color: white;
    font-weight: bold; cursor: pointer; margin: 5px 4px 5px 0;
}
button.secondary { background: #68738b; color: white; }
select, textarea, input {
    border: 1px solid var(--border); background: var(--panel);
    color: var(--text); width: 100%; margin: 7px 0 12px;
}
textarea { min-height: 100px; resize: vertical; }
video {
    width: 100%; background: #10131b; border-radius: 12px;
    min-height: 220px; max-height: 430px; object-fit: cover;
}
.result {
    border: 1px solid var(--border); border-radius: 10px;
    padding: 12px; min-height: 50px; overflow-wrap: anywhere;
}
.muted { color: var(--muted); }
.history-item {
    border-bottom: 1px solid var(--border); padding: 10px 0;
    overflow-wrap: anywhere;
}
.status { color: var(--muted); min-height: 24px; }
@media (max-width: 760px) {
    .grid { grid-template-columns: 1fr; }
    .full { grid-column: auto; }
}
</style>
</head>
<body>
<header>
    <h1>BridgeSign 🤝</h1>
    <div>
        Welcome, <strong>{{ name }}</strong>
        &nbsp; | &nbsp;
        <a href="{{ url_for('logout') }}">Log out</a>
    </div>
</header>

<main>
    <div class="welcome">
        <h2>Your communication workspace</h2>
        <p>Use speech, text, and supported basic hand gestures in one place.</p>
    </div>

    <div class="grid">
        <section class="panel">
            <h2>🤟 Hand gesture to text</h2>
            <p class="muted">Allow camera access. This demo recognizes a few basic hand poses, not full ISL.</p>

            <label for="language">Sign-language preference</label>
            <select id="language">
                <option value="ISL">Indian Sign Language (ISL)</option>
                <option value="ASL">American Sign Language (ASL)</option>
                <option value="BSL">British Sign Language (BSL)</option>
                <option value="Other">Other / not selected</option>
            </select>

            <video id="camera" autoplay playsinline muted></video>
            <button id="startCamera">Start camera</button>
            <button id="stopCamera" class="secondary">Stop camera</button>
            <p id="cameraStatus" class="status" aria-live="polite">Camera is off.</p>
            <div class="result" id="gestureResult" aria-live="polite">Recognized gesture will appear here.</div>
            <button id="addGesture">Add gesture to message</button>
        </section>

        <section class="panel">
            <h2>🎙️ Speech to text</h2>
            <p class="muted">Uses your browser's speech-recognition support. Availability varies by browser and language.</p>

            <label for="speechLanguage">Spoken language</label>
            <select id="speechLanguage">
                <option value="en-IN">English (India)</option>
                <option value="hi-IN">Hindi</option>
                <option value="te-IN">Telugu</option>
                <option value="en-US">English (US)</option>
            </select>

            <button id="startSpeech">Start listening</button>
            <button id="stopSpeech" class="secondary">Stop listening</button>
            <div class="result" id="speechResult" aria-live="polite">Spoken words will appear here.</div>
            <button id="addSpeech">Add speech to message</button>
        </section>

        <section class="panel full">
            <h2>💬 Communication panel</h2>
            <p class="muted">Type a message or add recognized speech or a gesture. BridgeSign will not automatically send it to anyone.</p>
            <textarea id="message" maxlength="2000" placeholder="Type a message here..."></textarea>
            <button id="speakMessage">Read message aloud</button>
            <button id="saveMessage">Save to this browser's history</button>
            <button id="clearMessage" class="secondary">Clear message</button>
            <p id="messageStatus" class="status" aria-live="polite"></p>
        </section>

        <section class="panel">
            <h2>🕘 Conversation history</h2>
            <p class="muted">History is stored in this browser only, not in the server database.</p>
            <div id="history"></div>
            <button id="clearHistory" class="secondary">Clear browser history</button>
        </section>

        <section class="panel">
            <h2>♿ Accessibility</h2>
            <p>Change the appearance to make the page easier to use.</p>
            <button id="darkMode">Toggle dark mode</button>
            <button id="largeText">Toggle large text</button>
            <button id="contrast">Toggle high contrast</button>
            <p class="muted">These settings are kept in this browser.</p>
        </section>
    </div>
</main>

<script>
const camera = document.getElementById("camera");
const cameraStatus = document.getElementById("cameraStatus");
const gestureResult = document.getElementById("gestureResult");
const speechResult = document.getElementById("speechResult");
const message = document.getElementById("message");
const messageStatus = document.getElementById("messageStatus");

let cameraStream = null;
let handLandmarker = null;
let cameraTimer = null;
let recognizer = null;
let lastGesture = "";
let lastGestureTime = 0;

function addText(text) {
    if (!text || !text.trim()) return;
    message.value = (message.value + " " + text.trim()).trim();
}

function safeHistory() {
    try {
        return JSON.parse(localStorage.getItem("bridgesign_history") || "[]");
    } catch (e) {
        return [];
    }
}

function renderHistory() {
    const area = document.getElementById("history");
    area.replaceChildren();
    const items = safeHistory();

    if (!items.length) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "No saved messages yet.";
        area.appendChild(p);
        return;
    }

    items.slice().reverse().forEach(item => {
        const div = document.createElement("div");
        div.className = "history-item";
        const strong = document.createElement("strong");
        strong.textContent = item.time;
        const p = document.createElement("p");
        p.textContent = item.text;
        div.append(strong, p);
        area.appendChild(div);
    });
}

document.getElementById("saveMessage").addEventListener("click", () => {
    const text = message.value.trim();
    if (!text) {
        messageStatus.textContent = "Enter a message first.";
        return;
    }
    const items = safeHistory();
    items.push({
        text: text,
        time: new Date().toLocaleString()
    });
    try {
        localStorage.setItem("bridgesign_history", JSON.stringify(items.slice(-100)));
        renderHistory();
        messageStatus.textContent = "Saved in this browser.";
    } catch (e) {
        messageStatus.textContent = "Could not save browser history.";
    }
});

document.getElementById("clearHistory").addEventListener("click", () => {
    localStorage.removeItem("bridgesign_history");
    renderHistory();
});

document.getElementById("clearMessage").addEventListener("click", () => {
    message.value = "";
    messageStatus.textContent = "";
});

document.getElementById("speakMessage").addEventListener("click", () => {
    const text = message.value.trim();
    if (!text) {
        messageStatus.textContent = "Enter a message first.";
        return;
    }
    if (!("speechSynthesis" in window)) {
        messageStatus.textContent = "Text-to-speech is not supported in this browser.";
        return;
    }
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
});

document.getElementById("addGesture").addEventListener("click", () => {
    addText(gestureResult.textContent);
});

document.getElementById("addSpeech").addEventListener("click", () => {
    addText(speechResult.textContent);
});

document.getElementById("darkMode").addEventListener("click", () => {
    document.body.classList.toggle("dark");
    localStorage.setItem("bridgesign_dark", document.body.classList.contains("dark"));
});

document.getElementById("largeText").addEventListener("click", () => {
    document.body.classList.toggle("large");
    localStorage.setItem("bridgesign_large", document.body.classList.contains("large"));
});

document.getElementById("contrast").addEventListener("click", () => {
    document.body.classList.toggle("high-contrast");
    localStorage.setItem("bridgesign_contrast", document.body.classList.contains("high-contrast"));
});

if (localStorage.getItem("bridgesign_dark") === "true") document.body.classList.add("dark");
if (localStorage.getItem("bridgesign_large") === "true") document.body.classList.add("large");
if (localStorage.getItem("bridgesign_contrast") === "true") document.body.classList.add("high-contrast");

renderHistory();


// Speech recognition
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

if (SpeechRecognition) {
    recognizer = new SpeechRecognition();
    recognizer.continuous = true;
    recognizer.interimResults = true;

    recognizer.onresult = event => {
        let text = "";
        for (let i = 0; i < event.results.length; i++) {
            text += event.results[i][0].transcript + " ";
        }
        speechResult.textContent = text.trim() || "Listening...";
    };

    recognizer.onerror = event => {
        speechResult.textContent = "Speech error: " + event.error;
    };

    recognizer.onend = () => {
        document.getElementById("startSpeech").disabled = false;
    };

    document.getElementById("startSpeech").addEventListener("click", () => {
        recognizer.lang = document.getElementById("speechLanguage").value;
        try {
            recognizer.start();
            document.getElementById("startSpeech").disabled = true;
            speechResult.textContent = "Listening...";
        } catch (e) {
            speechResult.textContent = "Speech recognition is already running.";
        }
    });

    document.getElementById("stopSpeech").addEventListener("click", () => {
        recognizer.stop();
        document.getElementById("startSpeech").disabled = false;
    });
} else {
    speechResult.textContent = "Speech recognition is not supported in this browser. Try a compatible browser.";
    document.getElementById("startSpeech").disabled = true;
    document.getElementById("stopSpeech").disabled = true;
}


// Basic webcam hand-pose demo using MediaPipe.
// These pose labels are not translations of actual ISL signs.
async function loadHandModel() {
    const vision = await import(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14"
    );
    const files = await vision.FilesetResolver.forVisionTasks(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm"
    );

    handLandmarker = await vision.HandLandmarker.createFromOptions(files, {
        baseOptions: {
            modelAssetPath:
              "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
            delegate: "GPU"
        },
        runningMode: "VIDEO",
        numHands: 1
    });
}

function distance(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
}

function detectPose(points) {
    // Compare fingertips with their middle joints.
    // This is only a rough open/closed-finger heuristic.
    const tips = [8, 12, 16, 20];
    const joints = [6, 10, 14, 18];
    let extended = 0;

    for (let i = 0; i < tips.length; i++) {
        if (distance(points[tips[i]], points[0]) >
            distance(points[joints[i]], points[0]) * 1.12) {
            extended++;
        }
    }

    if (extended >= 4) return "Open hand detected";
    if (extended === 0) return "Closed hand detected";
    if (extended === 1) return "One-finger-like pose detected";
    return "Partially open hand detected";
}

async function detectFrame() {
    if (!cameraStream || !handLandmarker || camera.readyState < 2) return;

    try {
        const result = handLandmarker.detectForVideo(camera, performance.now());
        if (result.landmarks && result.landmarks.length) {
            const label = detectPose(result.landmarks[0]);
            const now = Date.now();

            if (label !== lastGesture || now - lastGestureTime > 2500) {
                gestureResult.textContent = label;
                lastGesture = label;
                lastGestureTime = now;
            }
        } else {
            gestureResult.textContent = "No hand detected.";
        }
    } catch (e) {
        cameraStatus.textContent = "Could not process the camera frame.";
    }
}

document.getElementById("startCamera").addEventListener("click", async () => {
    try {
        cameraStatus.textContent = "Starting camera...";
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            throw new Error("Camera access is unavailable. Open the app on localhost.");
        }

        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: "user" },
            audio: false
        });
        camera.srcObject = cameraStream;
        await camera.play();

        if (!handLandmarker) {
            cameraStatus.textContent = "Loading hand recognition model...";
            await loadHandModel();
        }

        cameraStatus.textContent = "Camera running. Show one hand to the camera.";
        if (cameraTimer) clearInterval(cameraTimer);
        cameraTimer = setInterval(detectFrame, 250);
    } catch (e) {
        cameraStatus.textContent = "Camera/model error: " + e.message;
        stopCamera();
    }
});

function stopCamera() {
    if (cameraTimer) {
        clearInterval(cameraTimer);
        cameraTimer = null;
    }
    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }
    camera.srcObject = null;
    cameraStatus.textContent = "Camera is off.";
}

document.getElementById("stopCamera").addEventListener("click", stopCamera);
window.addEventListener("beforeunload", stopCamera);
</script>
</body>
</html>
"""


# --------------------------------------------------
# 5. ADMIN LOGIN AND DASHBOARD HTML
# --------------------------------------------------

ADMIN_LOGIN_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BridgeSign Admin Login</title>
<style>
body {
    font-family: Arial, sans-serif; background: #f1f3fb;
    color: #202944; display: grid; place-items: center;
    min-height: 100vh; margin: 0; padding: 20px;
}
.card {
    background: white; padding: 28px; border-radius: 16px;
    width: 100%; max-width: 420px;
}
input, button {
    width: 100%; padding: 12px; margin-top: 12px;
    border-radius: 8px; font-size: 16px;
}
input { border: 1px solid #ccd2e3; }
button {
    border: 0; background: #4355d8; color: white;
    font-weight: bold; cursor: pointer;
}
a { color: #4355d8; }
.error { color: #b42318; }
</style>
</head>
<body>
<div class="card">
    <h1>BridgeSign Admin</h1>
    {% for message in get_flashed_messages() %}
        <p class="error">{{ message }}</p>
    {% endfor %}
    {% if not configured %}
        <p class="error">Admin login is not configured. Set BRIDGESIGN_ADMIN_PASSWORD before starting the app.</p>
    {% else %}
        <form method="POST">
            <label for="password">Administrator password</label>
            <input id="password" type="password" name="password" required>
            <button type="submit">Log in as administrator</button>
        </form>
    {% endif %}
    <p><a href="{{ url_for('index') }}">Back to BridgeSign</a></p>
</div>
</body>
</html>
"""


ADMIN_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BridgeSign Admin Dashboard</title>
<style>
body {
    margin: 0; padding: 24px; font-family: Arial, sans-serif;
    color: #202944; background: #f4f6fc;
}
main { max-width: 1100px; margin: auto; }
.top { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
.card {
    background: white; border-radius: 14px; padding: 18px;
    margin: 16px 0; overflow-x: auto;
}
.stats { display: flex; gap: 16px; flex-wrap: wrap; }
.stat { background: #e8ecff; padding: 18px; border-radius: 12px; min-width: 160px; }
table { border-collapse: collapse; width: 100%; background: white; }
th, td { text-align: left; padding: 10px; border-bottom: 1px solid #e1e6f1; }
th { background: #eef1ff; }
a { color: #3549c9; }
</style>
</head>
<body>
<main>
    <div class="top">
        <div>
            <h1>BridgeSign Admin Dashboard</h1>
            <p>View demo users and recorded successful demo logins.</p>
        </div>
        <p><a href="{{ url_for('admin_logout') }}">Admin logout</a></p>
    </div>

    <div class="stats">
        <div class="stat"><strong>Total demo users</strong><h2>{{ total_users }}</h2></div>
        <div class="stat"><strong>Recorded logins</strong><h2>{{ total_logins }}</h2></div>
    </div>

    <section class="card">
        <h2>Registered demo users</h2>
        {% if users %}
        <table>
            <thead><tr><th>ID</th><th>Display name</th><th>First registered (UTC)</th></tr></thead>
            <tbody>
            {% for user in users %}
                <tr>
                    <td>{{ user["id"] }}</td>
                    <td>{{ user["display_name"] }}</td>
                    <td>{{ user["created_at"] }}</td>
                </tr>
            {% endfor %}
            </tbody>
        </table>
        {% else %}
            <p>No demo users have logged in yet.</p>
        {% endif %}
    </section>

    <section class="card">
        <h2>Recent login history</h2>
        {% if logins %}
        <table>
            <thead><tr><th>Login ID</th><th>User</th><th>Login time (UTC)</th><th>Status</th></tr></thead>
            <tbody>
            {% for item in logins %}
                <tr>
                    <td>{{ item["id"] }}</td>
                    <td>{{ item["display_name"] }}</td>
                    <td>{{ item["login_time"] }}</td>
                    <td>{{ item["status"] }}</td>
                </tr>
            {% endfor %}
            </tbody>
        </table>
        {% else %}
            <p>No logins recorded yet.</p>
        {% endif %}
    </section>

    <p><a href="{{ url_for('home') }}">Return to the BridgeSign app</a></p>
</main>
</body>
</html>
"""


# --------------------------------------------------
# 6. ROUTES: LOGIN, HOME AND LOGOUT
# --------------------------------------------------

@app.route("/", methods=["GET", "POST"])
def index():
    if session.get("user_id"):
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()

        if not name or len(name) > 60:
            flash("Enter a name between 1 and 60 characters.")
            return redirect(url_for("index"))

        if not phone.isdigit() or len(phone) != 10:
            flash("Enter a valid 10-digit demo phone number.")
            return redirect(url_for("index"))

        # Store a hash of the phone number rather than the raw number.
        # This is for identifying repeat demo logins, not authentication.
        phone_key = hashlib.sha256(phone.encode("utf-8")).hexdigest()
        timestamp = now_utc()

        with get_db() as conn:
            user = conn.execute(
                "SELECT id FROM users WHERE phone_key = ?",
                (phone_key,)
            ).fetchone()

            if user is None:
                cursor = conn.execute(
                    """INSERT INTO users
                       (display_name, phone_key, created_at)
                       VALUES (?, ?, ?)""",
                    (name, phone_key, timestamp)
                )
                user_id = cursor.lastrowid
            else:
                user_id = user["id"]
                conn.execute(
                    "UPDATE users SET display_name = ? WHERE id = ?",
                    (name, user_id)
                )

            conn.execute(
                """INSERT INTO login_history
                   (user_id, login_time, status)
                   VALUES (?, ?, ?)""",
                (user_id, timestamp, "success")
            )

        session.clear()
        session["user_id"] = user_id
        session["name"] = name
        return redirect(url_for("home"))

    return render_template_string(LOGIN_HTML)


@app.route("/home")
def home():
    if not session.get("user_id"):
        return redirect(url_for("index"))

    return render_template_string(
        HOME_HTML,
        name=session.get("name", "User")
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# --------------------------------------------------
# 7. ROUTES: ADMIN DASHBOARD
# --------------------------------------------------

def admin_required(view_function):
    @wraps(view_function)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view_function(*args, **kwargs)
    return wrapped


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        supplied = request.form.get("password", "")

        if not ADMIN_PASSWORD:
            flash("Admin password is not configured.")
        elif hmac.compare_digest(supplied, ADMIN_PASSWORD):
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Incorrect administrator password.")

    return render_template_string(
        ADMIN_LOGIN_HTML,
        configured=bool(ADMIN_PASSWORD)
    )


@app.route("/admin")
@admin_required
def admin_dashboard():
    with get_db() as conn:
        total_users = conn.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        total_logins = conn.execute(
            "SELECT COUNT(*) FROM login_history"
        ).fetchone()[0]

        users = conn.execute(
            """SELECT id, display_name, created_at
               FROM users ORDER BY id DESC"""
        ).fetchall()

        logins = conn.execute(
            """SELECT login_history.id, users.display_name,
                      login_history.login_time, login_history.status
               FROM login_history
               JOIN users ON users.id = login_history.user_id
               ORDER BY login_history.id DESC
               LIMIT 100"""
        ).fetchall()

    return render_template_string(
        ADMIN_HTML,
        total_users=total_users,
        total_logins=total_logins,
        users=users,
        logins=logins
    )


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin_login"))


# --------------------------------------------------
# 8. START THE APP
# --------------------------------------------------

if __name__ == "__main__":
    print("BridgeSign is starting...")
    print("Open http://127.0.0.1:5000 in your browser.")
    if not ADMIN_PASSWORD:
        print("Admin dashboard disabled until BRIDGESIGN_ADMIN_PASSWORD is set.")

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False
    )
