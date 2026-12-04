"""Flask entry point and routes. Owner: Noman Akhtar.
Routes validate input and call module functions. No calculations here.
"""
from flask import Flask

app = Flask(__name__)


@app.route("/")
def index():
    return "BijliSamajh skeleton is running."


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
