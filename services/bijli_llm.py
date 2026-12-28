"""Local Qwen inference with account-scoped numeric evidence."""
import subprocess
import tempfile
import json
import logging
from pathlib import Path
import re
from threading import Lock

from services.dashboard import dashboard, month, daily, imports

MODEL = Path(__file__).resolve().parents[1] / "instance/qwen2.5-1.5b-instruct-q4_k_m.gguf"
LOCK = Lock()
LANGS = {"en": "English", "ur": "Urdu in Urdu script", "roman": "Roman Urdu in Latin letters, e.g. Aap ka bill"}


EXE = MODEL.parent / "llama-cpu" / "llama-completion.exe"


def available():
    return MODEL.is_file() and EXE.is_file()


def complete(system, user, grammar):
    prompt = (f"<|im_start|>system\n{system}<|im_end|>\n"
              f"<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n")
    # Keep account data out of process arguments. Clean up the private prompt even on timeout.
    with LOCK, tempfile.NamedTemporaryFile(mode="w", encoding="utf8", delete_on_close=False) as file:
        file.write(prompt)
        file.close()
        run = subprocess.run([str(EXE), "-m", str(MODEL), "-f", file.name, "-no-cnv",
                              "-t", "4", "-c", "3072", "-n", "12", "--grammar", grammar, "--temp", "0.15",
                              "--seed", "42", "--no-warmup", "--no-display-prompt"],
                             cwd=EXE.parent, capture_output=True, check=True, timeout=65,
                             creationflags=subprocess.CREATE_NO_WINDOW)
    text = run.stdout.decode("utf8").strip()
    return text.removesuffix("[end of text]").strip() if text.endswith("[end of text]") else ""


def language(question, choice):
    if choice in LANGS:
        return choice
    if re.search(r"[\u0600-\u06ff]", question):
        return "ur"
    if re.search(r"\b(mera|meri|mere|kitna|kitni|kyun|kiun|kya|kaise|bijli|zyada|hai|hain|batao|samjhao|kam|roman urdu|kharch|mujhe|kitne)\b", question, re.I):
        return "roman"
    return "en"


def generate(question, topics, facts):
    system = ("Select the most relevant electricity bill explanation for this question. "
              "Use saving for conservation tips, charges for high prices, comparison for changes, "
              "due for payment dates, unknown for unrelated questions. Reply with one allowed word: "
              + ", ".join(topics))
    grammar = "root ::= " + " | ".join(json.dumps(k) for k in topics)
    return complete(system, "Bill: " + json.dumps(facts, ensure_ascii=False) +
                    "\nQuestion: " + question.replace("<|", ""), grammar)


def explain(question, records, selected, choice, enabled):
    lang = language(question, choice)
    def tr(en, ur, roman):
        return {"en":en, "ur":ur, "roman":roman}[lang]

    view = dashboard(records, selected)
    bill = view["latest"]
    if selected is not None and (not bill or bill["id"] != selected):
        raise ValueError("Choose a verified bill from your account.")
    if not bill:
        return tr("There is no verified bill yet. Upload and confirm a bill first.",
                  "پہلے اپنا بل اپ لوڈ کریں اور اس کی تصدیق کریں۔",
                  "Pehle apna bill upload aur confirm karein."), False, None
    facts = {}
    lines = [tr("Bill", "بل", "Bill") + f" #{bill['id']}  ·  {month(bill)}"]
    def add(key, label, value, unit=""):
        if value is not None:
            facts[key] = value
            lines.append(f"{label} — {value} {unit}".strip())

    add("payable", tr("Payable", "واجب الادا", "Adaigi"), bill.get("payable_amount"), "PKR")
    add("due_date", tr("Due date", "آخری تاریخ", "Aakhri tareekh"), bill.get("due_date"))
    add("reported_usage", tr("Usage", "استعمال", "Istemaal"), bill.get("reported_units"), "kWh")
    add("billing_days", tr("Billing days","بل کے دن","Bill ke din"), bill.get("billing_days"))
    if daily(bill) is not None:
        add("daily_kWh", tr("Daily average","روزانہ اوسط","Rozana ausat"), round(daily(bill),2), "kWh")
    add("daily_change",tr("Daily change","روزانہ استعمال میں فرق","Rozana farq"),view["delta"])
    add("grid_imports", tr("Grid imports","گرڈ سے لی گئی بجلی","Grid se li gayi bijli"), imports(bill), "kWh")
    for key, label in [("peak",tr("Peak import","پیک درآمد","Peak import")),
                       ("offpeak",tr("Off-peak import","آف پیک درآمد","Off-peak import")),
                       ("exported",tr("Off-peak export","آف پیک برآمد","Off-peak export"))]:
        add(key, label, view["solar"].get(key), "kWh")
    labels = {"energy":"بجلی", "tax":"ٹیکس", "fuel":"فیول ایڈجسٹمنٹ", "arrears":"بقایا",
              "fixed":"مقررہ چارجز","quarterly":"سہ ماہی ایڈجسٹمنٹ","duty":"ڈیوٹی","gst":"جی ایس ٹی",
              "tv":"ٹی وی فیس","adjustment":"ایڈجسٹمنٹ","surcharge":"سرچارج"}
    for key, value in bill.get("charges", {}).items():
        if key in labels:
            add(key, labels[key] if lang=="ur" else key.title(), value, "PKR")
    if bill.get("charges"):
        add("unitemized_difference",tr("Payable minus items","رقم کا فرق","Raqam ka farq"),
            str(view["charges"]["difference"]) if view["charges"]["difference"] is not None else None,"PKR")
    if view["solar"]:
        tip = tr("Compare peak and off-peak imports. Check your tariff before moving flexible loads.",
                 "پیک اور آف پیک استعمال کا موازنہ کریں۔ وقت بدلنے سے پہلے ٹیرف دیکھیں۔",
                 "Peak aur off-peak import dekhein. Istemaal ka waqt badalne se pehle tariff check karein.")
    elif not bill.get("charges"):
        tip = tr("The exact cost breakdown is missing. Confirm taxes and adjustments before attributing the amount to usage.",
                 "چارجز کی تفصیل موجود نہیں۔ بل کی وجہ سمجھنے کے لیے ٹیکس اور ایڈجسٹمنٹ دیکھیں۔",
                 "Charges ki tafseel mojood nahi. Bill samajhne ke liye tax aur adjustments check karein.")
    else:
        tip = tr(view["tips"][0], "اپنے بل کے چارجز اور روزانہ استعمال کا پچھلے مہینے سے موازنہ کریں۔",
                 "Apne charges aur rozana istemaal ka pichlay mahine se muqabla karein.")
    if view["delta"] is None and re.search(r"compare|previous|last month|pichl|پچھل|زیادہ|high|zyada", question, re.I):
        lines.append(tr("No comparable preceding month for daily use.",
                        "روزانہ استعمال کے موازنے کے لیے پچھلے مہینے کا مناسب ریکارڈ موجود نہیں۔",
                        "Rozana istemaal ke muqable ke liye pichlay mahine ka record maujood nahi."))
        facts["comparable_previous_month"] = False
    if not bill.get("charges"):
        facts["itemized_charges_available"] = False
        lines.append(tr("Individual charges were not saved.",
                        "انفرادی چارجز محفوظ نہیں کیے گئے۔", "Alag charges save nahi huay."))
    if view["solar"]:
        lines.append(tr("Grid imports exclude solar power used directly at home.",
                        "گرڈ سے لی گئی بجلی میں گھر پر براہ راست استعمال ہونے والی شمسی بجلی شامل نہیں۔",
                        "Grid import mein ghar par seedha istemaal hone wali solar bijli shamil nahi."))
    if re.search(r"meter|reading|میٹر|ریڈنگ", question, re.I):
        add("previous_reading", tr("Previous reading", "پچھلی ریڈنگ", "Pichli reading"), bill.get("previous_reading"))
        add("current_reading", tr("Current reading", "موجودہ ریڈنگ", "Maujooda reading"), bill.get("current_reading"))
        if bill.get("reading_register"):
            lines.append(tr("Off-peak imports only.", "صرف آف پیک درآمد۔", "Sirf off-peak import."))
    if re.search(r"save|saving|reduce|kam|bach|کم|بچ", question, re.I) and daily(bill):
        target = daily(bill) * .9
        add("illustrative_daily_target_kwh", tr("Example daily target for 10% less use",
            "دس فیصد کمی کے لیے روزانہ کا مثالی ہدف", "10% kami ke liye rozana misaali hadaf"), round(target,2), "kWh")
        tip = tr("Record your meter at the same time each day and compare the difference with this target.",
                 "روزانہ ایک ہی وقت پر میٹر کی ریڈنگ لیں اور فرق کا اس ہدف سے موازنہ کریں۔",
                 "Roz aik hi waqt par meter reading lein aur farq ka is hadaf se muqabla karein.")
    options = {
        "overview": tr("The payable amount includes the recorded charges and any credits. Check the amount due separately from electricity use.",
                       "قابل ادا رقم میں چارجز اور کریڈٹ شامل ہو سکتے ہیں۔ بجلی کے استعمال اور رقم کو الگ الگ دیکھیں۔",
                       "Bill ki raqam mein charges aur credits shamil ho sakte hain. Units aur adaigi alag dekhein."),
        "saving": tip,
        "due": tr("Use the printed due date and check whether payment has already been made. I cannot check payment status.",
                  "بل پر آخری تاریخ اور ادائیگی کی رسید دیکھیں۔ میں ادائیگی کی تصدیق نہیں کر سکتا۔",
                  "Bill ki aakhri tareekh aur receipt dekhein. Main payment ki tasdeeq nahi kar sakta."),
        "comparison": tr("Compare daily use across consecutive bills. A higher payable amount alone does not establish greater usage.",
                         "مسلسل دو بلوں کا روزانہ استعمال دیکھیں۔ زیادہ رقم کا مطلب لازماً زیادہ استعمال نہیں ہے۔",
                         "Lagataar do bills ka rozana istemaal dekhein. Zyada raqam ka matlab zaroori nahi ke units bhi zyada hain."),
        "unknown": tr("I can explain confirmed electricity bills. I cannot access utility systems or verify an overcharge.",
                      "میں تصدیق شدہ بل سمجھا سکتا ہوں لیکن بجلی کمپنی کے ریکارڈ تک رسائی نہیں ہے۔",
                      "Main confirmed bill samjha sakta hoon lekin company ke record tak rasai nahi hai.")
    }
    if "fuel" in facts:
        options["fuel"] = tr("The fuel adjustment is a separate line. Compare it with the previous bill before attributing a price increase to usage.",
                             "فیول ایڈجسٹمنٹ الگ مد ہے۔ زیادہ رقم کی وجہ سمجھنے کے لیے اس کا پچھلے بل سے موازنہ کریں۔",
                             "Fuel adjustment alag mad hai. Raqam barhne ki wajah samajhne ke liye isay pichlay bill se milayein.")
    if view["solar"]:
        options["solar"] = tr("Exports are energy sent to the grid. Check the credit on your bill separately. Exports alone do not determine the payable amount.",
                             "برآمد وہ بجلی ہے جو آپ نے گرڈ کو دی۔ بل میں اس کا کریڈٹ الگ دیکھیں۔ صرف برآمد سے واجب الادا رقم معلوم نہیں ہوتی۔",
                             "Export woh bijli hai jo aap ne grid ko di. Bill par iska credit alag dekhein. Sirf export se adaigi ka pata nahi chalta.")
    if daily(bill) is not None:
        options["usage"] = tr("The daily average divides billed units by billing days. Track meter differences over a week to check your pace.",
                             "روزانہ اوسط کے لیے یونٹوں کو بل کے دنوں پر تقسیم کیا جاتا ہے۔ ایک ہفتہ میٹر کی ریڈنگ کا فرق دیکھیں۔",
                             "Rozana ausat ke liye units ko bill ke dinon par divide karte hain. Aik hafta meter readings ka farq dekhein.")
    if bill.get("charges"):
        options["charges"] = tr("Compare the itemized subtotal with the payable amount. Check any remaining difference against printed credits, adjustments and arrears.",
                                "چارجز کا مجموعہ قابل ادا رقم سے ملائیں۔ فرق ہو تو کریڈٹ، ایڈجسٹمنٹ اور بقایا دیکھیں۔",
                                "Charges ka majmooa bill ki raqam se milayein. Farq ho to credit, adjustments aur baqaya dekhein.")
    result = None
    if enabled and available():
        try:
            topic = generate(question, list(options), facts)
            if topic in options:
                result = options[topic]
                if topic != "unknown" and result != tip:
                    result += "\n" + tip
        except Exception as exc:
            logging.getLogger(__name__).warning("Local inference failed (%s)", type(exc).__name__)
    return "\n".join(lines) + "\n\n" + (result or tip), bool(result), bill["id"]
