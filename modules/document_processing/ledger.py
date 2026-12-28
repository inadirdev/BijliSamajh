"""Read the paired six-row ledgers printed below the current statement."""
import re
import numpy as np
import pytesseract
from PIL import Image, ImageOps, ImageFilter


def scan(image, layout):
    rgb = np.asarray(image, dtype=np.int16)
    blue = (rgb[:,:,2]-rgb[:,:,0] > 60) & (rgb[:,:,0] < 90)
    lines = np.where(blue.mean(axis=1) > .38)[0]
    bands = [g for g in np.split(lines,np.where(np.diff(lines)>1)[0]+1) if len(g)>5]
    if len(bands)<4:
        return []
    band = bands[3]
    xs = np.where(blue[band].mean(axis=0)>.2)[0]
    bar = max(np.split(xs,np.where(np.diff(xs)>6)[0]+1),key=len)
    # Geometry measured relative to the blue history strip.
    if layout == 'ami':
        left,width,y,step = 94,577,55,16.25
        cols = [(97,150),(208,252),(256,308),(318,375)]
        shift = 295
    elif layout == 'protected':
        left,width,y,step = 40,643,61,23.6
        cols = [(45,94),(157,209),(219,273),(295,356)]
        shift = 320
    else:
        left,width,y,step = 94,549,47,18.2
        cols = [(98,145),(194,238),(245,294),(303,365)]
        shift = 273
    scale = len(bar)/width
    gray = image.convert("L")
    sheet = Image.new("L",(1100,12*120),255)
    for i in range(12):
        cy = band[0]+(y+step*(i%6))*scale
        for j,(l,r) in enumerate(cols):
            x = bar[0]+(shift*(i//6)-left)*scale
            box = tuple(round(v) for v in (x+l*scale,cy-step*.44*scale,x+r*scale,cy+step*.44*scale))
            crop = gray.crop(box).resize((round((r-l)*4),round(step*3.52)),Image.Resampling.LANCZOS)
            sheet.paste(ImageOps.autocontrast(crop),(10+270*j,120*i+3))
    if layout == "protected":
        rows = recognize(sheet.resize((1400,1440)))
        retry = recognize(sheet.point(lambda v: 255 if v > 160 else 0))
        check = recognize(sheet.point(lambda v: 255 if v > 190 else 0))
        for row, other, confirm in zip(rows, retry, check):
            if other[1].isdigit() and (not row[1].isdigit() or other[1] == confirm[1]):
                row[1] = other[1]
    elif layout == "ami":
        rows = recognize(sheet)
        numeric = recognize(sheet.crop((270,0,1100,1440)), True)
        for row, other in zip(rows, numeric):
            row[1:] = other[:3]
    elif scale < 1.75:
        rows = recognize(sheet)
        thin = recognize(sheet.filter(ImageFilter.MaxFilter(3)))
        bold = recognize(sheet.filter(ImageFilter.MinFilter(3)))
        for row, a, b in zip(rows, thin, bold):
            if a[1].startswith(("-", "\u201c")):
                row[1] = a[1].replace("\u201c", "-")
            elif b[1].isdigit() and row[1].isdigit() and len(b[1]) == len(row[1]):
                row[1] = b[1]
            for j in (2,3):
                if not row[j].isdigit():
                    row[j] = next((v for v in (a[j], b[j]) if v.isdigit()), "")
            # No currency signs are printed in the integer units column.
            row[1] = row[1].replace("$", "5")
    else:
        rows = recognize(sheet)
    return rows


def recognize(sheet, numeric=False):
    config = "--psm 6" + (" -c tessedit_char_whitelist=0123456789,-" if numeric else "")
    if not numeric:
        lines = [line.split() for line in pytesseract.image_to_string(sheet,config=config,timeout=12).splitlines() if line.strip()]
        if len(lines)==12 and all(len(line)>=4 for line in lines):
            return [["".join(line[:-3]), *line[-3:]] for line in lines]
    data = pytesseract.image_to_data(sheet, config=config, timeout=12, output_type=pytesseract.Output.DICT)
    rows = [[""]*4 for _ in range(12)]
    for token,x,t,h in zip(data["text"],data["left"],data["top"],data["height"]):
        column = int(x * (1100 if not numeric else 830) / sheet.width / 270)
        if token and column < 4:
            rows[(t+h//2)//120][column] += token
    return rows


def ledger(image, layout, month):
    year, m = map(int,month.split("-"))
    matches = [0, 0]
    result = []
    for i,(label,*fields) in enumerate(scan(image,layout)):
        y, n = divmod(year*12+m-13+i,12)
        expected = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()[n]+str(y)[-2:]
        matches[i//6] += label.upper().replace("-","") == expected
        values = [int(v.replace(",","")) if re.fullmatch(r"-?(?:[0-9]{1,8}|[0-9]{1,2}(?:,[0-9]{3}){1,2})",v) else None for v in fields]
        result.append([f"{y:04d}-{n+1:02d}", *values])
    return result if min(matches) >= 2 else []
