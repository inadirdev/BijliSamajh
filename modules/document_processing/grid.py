"""Register a LESCO net-metering page against its printed horizontal rules."""
import re
from decimal import Decimal

import numpy as np
import pymupdf
import pytesseract
from PIL import Image, ImageOps

from .ocr_reader import _configure_tesseract
from .statement import calendar_value

# Reference coordinates in the layout's design grid, relative to the top rule.
CELLS = {
    "solar": (315, 110, 390, 125),
    "billing_month": (602, 92, 669, 105),
    "reading_date": (559, 126, 620, 138),
    "due_date": (595, 147, 680, 160),
    "tariff_label": (436, 163, 482, 176),
    "payable_amount": (545, 194, 601, 210),
    "grand": (485, 439, 514, 453),
    "charge_energy": (263, 321, 291, 334),
    "charge_tax": (264, 365, 291, 378),
    "charge_fuel": (478, 394, 514, 409),
    "charge_arrears": (493, 321, 514, 334),
    "current": (263, 380, 291, 394),
    "previous_reading": (274, 260, 315, 270),
    "current_reading": (364, 260, 401, 270),
    "offpeak": (454, 260, 488, 270),
    "peak": (655, 459, 696, 471),
    "exported": (620, 446, 653, 459),
    "prev_peak": (274, 270, 315, 278),
    "present_peak": (364, 270, 401, 278),
    "peak_row": (454, 269, 488, 278),
}


def page_image(path):
    if str(path).lower().endswith(".pdf"):
        with pymupdf.open(path) as doc:
            page = doc[0]
            zoom = min(220 / 72, 2800 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((2800, 2800))
        return image


def locate(gray):
    dark = np.asarray(gray) < 65
    for y in np.flatnonzero(dark.mean(axis=1) > .68):
        xs = np.flatnonzero(dark[y])
        x = int(xs[0])
        scale = float(xs[-1] - x) / 663
        if y + 420 * scale >= gray.height or scale < .55:
            continue
        # Require both the meter section and the statement heading.
        if all(dark[int(y + offset * scale):int(y + (offset + 9) * scale),
                    x:x + int(440 * scale)].mean(axis=1).max() > .82
               for offset in (151, 229, 410)):
            return {key: (round(x+(l-69)*scale), round(y+(a-77)*scale),
                          round(x+(r-69)*scale), round(y+(b-77)*scale))
                    for key, (l, a, r, b) in CELLS.items()}


def read_cells(gray, boxes, threshold=None, cells=CELLS):
    # Batch isolated cells into one OCR pass, preserving row identity if OCR skips a line.
    sheet = Image.new("L", (510, len(boxes)*84), 255)
    for i, (key, box) in enumerate(boxes.items()):
        l, a, r, b = cells[key]
        crop = gray.crop(box).resize((min(480,(r-l)*5), min(72,(b-a)*5)), Image.Resampling.LANCZOS)
        crop = ImageOps.autocontrast(crop)
        if threshold:
            crop = crop.point(lambda p: 255 if p > threshold else 0)
        sheet.paste(crop, (15, 84*i+6))
    data = pytesseract.image_to_data(sheet, config="--psm 6", timeout=15,
                                     output_type=pytesseract.Output.DICT)
    rows = [""] * len(boxes)
    for word, top in zip(data["text"], data["top"]):
        if word:
            rows[top//84] += word
    return dict(zip(boxes, rows))


def extract_grid(path):
    if str(path).lower().endswith(".pdf"):
        with pymupdf.open(path) as doc:
            if len(doc) != 1:
                return None
    image = page_image(path)
    gray = image.convert("L")
    boxes = locate(gray)
    cells = CELLS
    if not boxes:
        alternate = alternate_grid(image)
        if not alternate:
            return None
        cells, boxes = alternate
    _configure_tesseract()
    raw = read_cells(gray, boxes, cells=cells)
    if cells is AMI:
        if not raw["company"].upper().startswith("LAHORE") or "NETMETERING" not in raw["solar"].upper():
            return None
    elif cells in (COMPACT, PROTECTED):
        if not raw["company"].upper().startswith("MULTAN"):
            return None
    elif raw["solar"].lower() != "netmetering":
        return None
    retry = read_cells(gray, boxes, 155, cells)

    def number(key):
        for source in (raw, retry):
            token = source[key].rstrip(".")
            if re.fullmatch(r"-?(?:\d{1,9}|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?", token):
                return Decimal(token.replace(",", ""))

    values = {}
    raw["tariff_label"] = raw["tariff_label"].upper()
    if raw.get("category","").lower()=="protected":
        values["consumer_category"]="Protected"
    for key in ("reading_date", "due_date", "billing_month"):
        parts = re.fullmatch(r"(\d{1,2})?([A-Za-z]{3})(\d{2}|\d{4})", raw[key].rstrip("."))
        if parts:
            parsed = calendar_value("-".join(filter(None, parts.groups())), key == "billing_month")
            if parsed:
                values[key] = parsed
    if re.fullmatch(r"[A-Z]-\d[A-Z]?\(\d+\)[A-Z]?", raw["tariff_label"]):
        values["tariff_label"] = raw["tariff_label"]
    payable = number("payable_amount")
    if payable is not None and payable == number("grand"):
        values["payable_amount"] = float(payable)
    registers = {}
    standard = cells in (PROTECTED,COMPACT)
    triples = [("previous_reading","current_reading","reported_units" if standard else "offpeak")]
    if not standard:
        triples.append(("prev_peak","present_peak","peak"))
    if cells is AMI:
        triples.append(("prev_export","present_export","exported"))
    for previous,present,units in triples:
        start,end,amount = map(number,(previous,present,units))
        # The duplicate peak value in the meter table is larger than the summary.
        if cells is CELLS and units == "peak" and start is not None and end is not None:
            if amount != end - start and number("peak_row") == end - start:
                amount = end - start
                boxes["peak"] = boxes["peak_row"]
        if None not in (start,end,amount) and end-start == amount and start>=0 and amount>=0:
            if standard:
                values["reported_units"] = float(amount)
            else:
                registers[units] = float(amount)
            if previous=="previous_reading":
                values.update(previous_reading=float(start),current_reading=float(end))
    if cells is CELLS and number("exported") is not None:
        registers["exported"] = float(number("exported"))
    charges = {}
    prefix = "charge_" if cells is CELLS else ""
    energy,tax,current = map(number,(prefix+"energy",prefix+"tax","current"))
    if None not in (energy,tax,current) and energy+tax == current:
        charges.update(energy=str(energy),tax=str(tax))
        if standard:
            gross,subsidy = map(number,("gross","subsidy"))
            if None not in (gross,subsidy) and gross-subsidy == energy:
                values["subsidy_rs"] = str(subsidy)
                values["gross_energy_rs"] = str(gross)
    for key in ("fuel","arrears"):
        if prefix+key in boxes:
            amount=number(prefix+key)
            if amount is not None:
                charges[key]=str(amount)
    if not prefix:
        boxes.update({"charge_"+key:boxes[key] for key in charges})
    if not values.get("tariff_label") and not registers and "payable_amount" not in values:
        return None
    keys = set(values) | set(registers) | {"charge_"+k for k in charges}
    regions = {key: [round(n / size * 100, 3) for n, size in zip(
        boxes[key], (image.width, image.height, image.width, image.height))] for key in keys if key in boxes}
    values["provider_name"] = "MEPCO" if standard else "LESCO"
    if values.get("billing_month"):
        from .ledger import ledger
        layout = "ami" if cells is AMI else "protected" if cells is PROTECTED else "normal"
        try:
            rows = ledger(image, layout, values["billing_month"])
            if rows:
                values["printed_history"] = rows
        except (RuntimeError, ValueError, OSError):
            pass  # Optional history must never discard a readable current bill.
    return values, registers, charges, regions


# Reference cell rectangles relative to the consumer detail header's printed width.
PROTECTED = {
    "category":(302,64,361,78), "billing_month":(590,42,650,56),
    "reading_date":(541,79,597,91), "due_date":(584,103,656,116),
    "tariff_label":(425,120,474,134), "payable_amount":(522,154,574,172),
    "previous_reading":(249,220,291,235), "current_reading":(343,220,385,235),
    "reported_units":(444,216,478,232), "gross":(229,278,267,291),
    "subsidy":(229,295,267,308), "energy":(229,312,267,325),
    "tax":(229,329,267,342), "current":(229,346,267,360),
    "fuel":(466,367,505,381), "grand":(469,420,505,436),
    "company":(197,721,272,737),
}
AMI = {
    "company":(146,27,229,46), "billing_month":(542,155,603,171),
    "reading_date":(500,199,562,212), "due_date":(539,244,609,259),
    "tariff_label":(416,199,473,215), "payable_amount":(580,279,633,295),
    "previous_reading":(172,300,214,315), "current_reading":(322,300,365,315),
    "offpeak":(433,300,462,315), "prev_peak":(172,318,214,333),
    "present_peak":(322,318,365,333), "peak":(433,318,462,333),
    "prev_export":(172,336,214,351), "present_export":(322,336,365,351),
    "exported":(433,336,462,351), "energy":(210,438,268,451),
    "tax":(210,453,268,466), "current":(210,468,268,481),
    "grand":(223,484,268,498), "solar":(197,370,299,383),
}


COMPACT = {
    "category":(302,163,356,176), "billing_month":(566,144,616,155),
    "reading_date":(526,175,572,185), "due_date":(571,194,627,206),
    "tariff_label":(407,209,449,222), "payable_amount":(510,238,554,254),
    "previous_reading":(258,292,298,305), "current_reading":(338,292,378,305),
    "reported_units":(428,289,456,302), "gross":(249,338,275,349),
    "subsidy":(249,352,275,363), "energy":(249,365,275,376),
    "tax":(249,379,275,390), "current":(249,392,275,404),
    "fuel":(450,405,479,417), "grand":(450,447,479,459),
    "company":(262,32,310,47),
}


def alternate_grid(image):
    rgb = np.asarray(image, dtype=np.int16)
    blue = (rgb[:,:,2]-rgb[:,:,0] > 60) & (rgb[:,:,0] < 90)
    lines = np.where(blue.mean(axis=1) > .38)[0]
    bands = [g for g in np.split(lines,np.where(np.diff(lines)>1)[0]+1) if len(g)>5]
    if len(bands)<4:
        return
    xs = np.where(blue[bands[0]].mean(axis=0)>.15)[0]
    bar = max(np.split(xs,np.where(np.diff(xs)>6)[0]+1),key=len)
    if len(bar)<200:
        return
    for cells,x0,width,anchors in [(AMI,64,410,(104,263,383,579)),
                                   (COMPACT,71,411,(136,262,324,542)),
                                   (PROTECTED,30,480,(31,184,259,541))]:
        scale = len(bar)/width
        sy = (bands[2][0]-bands[0][0])/(anchors[2]-anchors[0])
        if abs(sy/scale-1)>.1 or any(abs((band[0]-bands[0][0])/sy-(a-anchors[0]))>6
               for a,band in zip(anchors[:3],bands)):
            continue
        if abs((bands[3][0]-bands[2][0])/scale-(anchors[3]-anchors[2]))>12:
            continue
        boxes = {}
        for key,(l,t,r,b) in cells.items():
            i=max([j for j,a in enumerate(anchors) if a<=t] or [0])
            boxes[key]=(round(bar[0]+(l-x0)*scale),round(bands[i][0]+(t-anchors[i])*sy),
                        round(bar[0]+(r-x0)*scale),round(bands[i][0]+(b-anchors[i])*sy))
        return cells,boxes
