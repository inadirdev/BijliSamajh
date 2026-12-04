"""Flask entry point and routes. Owner: Noman Akhtar.
Routes validate input and call module functions. No calculations here.
"""


"""Flask entry point and routes."""

from flask import Flask
import pytesseract
app = Flask(__name__)


@app.route("/")
def index():
    return "BijliSamajh skeleton is running."


@app.route("/health")
def health():
    return {"status": "running", "project": "BijliSamajh"}


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
