# BridgeSign 🤝

A web app prototype to help deaf, non-speaking and hearing people communicate.

## Features
- Basic hand pose detection from a webcam (MediaPipe)
- Speech to text in English, Hindi and Telugu (browser support varies)
- Text to speech (available voices depend on your device)
- Message history stored in the browser
- Dark mode, large text and high contrast
- Admin dashboard with SQLite login records

## Tech stack
Python, Flask, SQLite, JavaScript, HTML, CSS, MediaPipe

## Run locally
    pip install -r requirements.txt
    python app.py

Open http://127.0.0.1:5000. An internet connection is needed to load the hand model.

To enable the admin page, set a password before starting the app:

    # Windows PowerShell
    $env:BRIDGESIGN_ADMIN_PASSWORD="choose-a-password"
    # macOS / Linux
    export BRIDGESIGN_ADMIN_PASSWORD="choose-a-password"

## Limitations
- Detects simple hand poses only; it does not translate sign language.
- Demo login without phone verification. Not ready for public deployment.
