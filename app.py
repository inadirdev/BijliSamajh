"""Flask entry point and routes. Owner: Noman Akhtar.
Routes validate input and call module functions. No calculations here.
"""
from flask import Flask
import pytesseract

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

app = Flask(__name__)


@app.route("/")
def index():
    return "BijliSamajh skeleton is running."


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
